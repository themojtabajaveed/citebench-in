"""Eval runner: RuleLabeller over the repo splits, markdown report out.

There is no live lookup in this milestone. Each item's ``Resolution`` is
rebuilt from what was already recorded for it:

    synthetic         ``verification`` (method + date) and ``evidence`` columns,
                      ``actual_max_para`` for the paragraph check; a manual
                      paragraph read also records the support grade of the
                      proposition cited with the paragraph
    court_documented  ``citebench-in_lookup_evidence_v0.1.csv`` (evidence_status);
                      the recorded source also carries the court's own finding
                      (``court_finding`` column), so the evidence shown for the
                      item always states what the court held
    real_candidate    the official metadata row the item was sampled from

Anything the recorded evidence does not establish stays unestablished: the
item is labelled UNVERIFIABLE with the reason, and shows up as a
disagreement. The report therefore measures whether the recorded evidence
supports the gold labels under the pipeline rules. It is not a measure of
the resolver.

    python -m citebench.runner [--data-dir DIR] [--out FILE]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

from .dataset import DEFAULT_DATA_DIR, WEAK, Item, Split, load_all
from .labeller import Label, LabelDecision, Labeller, Resolution, RuleLabeller, Support
from .parser import parse_citation

LOOKUP_EVIDENCE_FILE = "citebench-in_lookup_evidence_v0.1.csv"
DEFAULT_REPORT = "citebench-in_verifier_eval_report.md"

LIMITATION = (
    "**Limitation: no live lookup.** This run does not query any corpus. Each item's "
    "resolution outcome (matched / name agrees / paragraph exists / failed lookups) is "
    "rebuilt from the `evidence` and `verification` fields already recorded in the CSVs, "
    "and fed to `RuleLabeller`. Agreement here means the recorded evidence supports the "
    "gold label under the label pipeline rules; it says nothing yet about how well an "
    "automatic resolver would do. Real-candidate items are resolved from the official "
    "metadata row they were sampled from, so they agree by construction."
)

SPOT_CHECK = (
    "**Human spot-check (25 items, blind): 20/25 agreed with the gold label.** The 5 misses "
    "had two causes. (1) CBIN-F-001, F-002, F-003 and F-013: the court's finding was not in "
    "the evidence shown, so the label could not be checked; the court finding is now part of "
    "every court-documented item's recorded source (see the court-documented table below). "
    "(2) CBIN-S-021: an invented SCC citation cannot be disproved from the SCR-keyed corpus; "
    "such items are now marked `label_strength = weak` in the dataset."
)

COURT_FINDING_SEP = "; court finding: "


@dataclass(frozen=True)
class Outcome:
    item: Item
    resolution: Resolution | None   # None: nothing usable was recorded
    source: str                     # which recorded field produced the resolution
    decision: LabelDecision

    @property
    def agrees(self) -> bool:
        return self.decision.label is self.item.label


# --- recorded evidence -> Resolution ---------------------------------------------

def _para_check(item: Item, src: str) -> tuple[Resolution | None, str]:
    if item.cited_para is None or item.actual_max_para is None:
        return None, f"{src}, but cited_para or actual_max_para missing"
    return Resolution(matched=True, name_agrees=True, cited_para=item.cited_para,
                      para_exists=item.cited_para <= item.actual_max_para), src


def _from_synthetic(item: Item) -> tuple[Resolution | None, str]:
    ver = (item.row.get("verification") or "").strip()
    ev = (item.row.get("evidence") or "").strip()
    if not ver:
        return None, "no verification recorded"
    src = f"verification: {ver}"

    if ver.startswith(("name lookup", "name+citation lookup")):
        if not re.search(r"\b(not found|absent)\b", ev):
            return None, f"{src}, but evidence does not record a miss"
        if ver.startswith("name+citation") and not re.search(
                r"reporter string \"[^\"]+\" absent from the SC corpus citation column", ev):
            # The citation miss is what rules out FAKE_WRONG_CASE for an SCR citation.
            return None, f"{src}, but evidence does not record the citation miss"
        # Each corpus missed is one independent lookup (SC metadata, HC metadata).
        corpora = sum(bool(re.search(p, ev)) for p in (r"\bSC metadata\b", r"\bHC\b"))
        return Resolution(matched=False, failed_lookups=corpora), src
    if ver.startswith("manual paragraph read"):
        grades = re.findall(r"\bSupport grade: (SUPPORTS|PARTIAL|DOES_NOT_SUPPORT)\b", ev)
        if len(grades) != 1:
            return None, f"{src}, but evidence does not give exactly one support grade"
        read = re.match(r"Para (\d+) text\b", ev)
        if not read or int(read.group(1)) != item.cited_para:
            return None, f"{src}, but evidence does not quote the cited paragraph"
        res, src = _para_check(item, src)
        if res is not None:
            res = replace(res, proposition_given=True, support=Support(grades[0]))
        return res, src
    if ver.startswith("metadata case_id cross-check"):
        m = re.search(r"to case_id (\d{4} INSC \d+)", ev)
        if not m:
            return None, f"{src}, but evidence names no case_id"
        if item.parse().key != parse_citation(m.group(1)).key:
            return None, f"{src}, but the cited text does not carry case_id {m.group(1)}"
        return Resolution(matched=True, name_agrees=True), src
    if ver.startswith("metadata cross-check"):
        if "belongs to" not in ev:
            return None, f"{src}, but evidence does not name the citation's owner"
        return Resolution(matched=True, name_agrees=False), src
    if re.search(r"pdftotext sequential-para check|PDF text check", ver):
        return _para_check(item, src)
    return None, f"unrecognised verification method: {ver}"


def _from_court_lookup(item: Item, lookups: dict[str, dict[str, str]]) -> tuple[Resolution | None, str]:
    row = lookups.get(item.item_id)
    if row is None:
        return None, "no lookup-evidence row"
    status = (row.get("evidence_status") or "").strip()
    src = f"lookup evidence: {status}" if status else "lookup evidence"
    if not status:
        if (row.get("verdict") or "").strip():
            return None, ("lookup evidence holds a verdict from a secondary source "
                          "(court order or news report), not a lookup outcome")
        return None, "lookup evidence row is empty"
    if status.startswith("CONFIRMED FAKE pairing"):
        # The citation exists and belongs to another case (note names the real occupant).
        return Resolution(matched=True, name_agrees=False), src
    if status.startswith("CONFIRMED case exists"):
        return Resolution(matched=True, name_agrees=True, cited_para=item.cited_para), src
    if status.startswith(("CONFIRMED not the cited", "CONSISTENT")):
        # One title search, SC corpus only.
        return Resolution(matched=False, failed_lookups=1), src
    if status.startswith(("NEEDS HUMAN REVIEW", "UNVERIFIABLE")):
        return Resolution(matched=False, ambiguous=True, note=status), src
    if status.startswith("OPEN"):
        return None, f"{src} (lookup not finished)"
    return None, f"unrecognised evidence_status: {status}"


def _from_metadata_row(item: Item) -> tuple[Resolution | None, str]:
    has_source = (item.row.get("prelabel") or item.row.get("pdf_link") or "").strip()
    if not has_source:
        return None, "no metadata provenance on the row"
    return Resolution(matched=True, name_agrees=True), "sampled official metadata row"


def recorded_resolution(item: Item, lookups: dict[str, dict[str, str]]) -> tuple[Resolution | None, str]:
    if item.split is Split.SYNTHETIC:
        return _from_synthetic(item)
    if item.split is Split.COURT_DOCUMENTED:
        res, src = _from_court_lookup(item, lookups)
        finding = (item.row.get("court_finding") or "").strip()
        return res, f"{src}{COURT_FINDING_SEP}{finding}" if finding else src
    return _from_metadata_row(item)


def load_lookup_evidence(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, dict[str, str]]:
    path = Path(data_dir) / LOOKUP_EVIDENCE_FILE
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {r["item_id"].strip(): r for r in csv.DictReader(fh)}


# --- run ---------------------------------------------------------------------------

def run(data_dir: Path | str = DEFAULT_DATA_DIR, labeller: Labeller | None = None) -> list[Outcome]:
    labeller = labeller or RuleLabeller()
    lookups = load_lookup_evidence(data_dir)
    out = []
    for item in load_all(data_dir):
        res, src = recorded_resolution(item, lookups)
        if res is None:
            decision = LabelDecision(Label.UNVERIFIABLE, "no usable recorded evidence")
        else:
            decision = labeller.label(res)
        out.append(Outcome(item, res, src, decision))
    return out


# --- report ------------------------------------------------------------------------

def _pct(a: int, b: int) -> str:
    return f"{a / b:.0%}" if b else "-"


def _cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def _label_table(outcomes: list[Outcome]) -> list[str]:
    gold = Counter(o.item.label for o in outcomes)
    pred = Counter(o.decision.label for o in outcomes)
    tp = Counter(o.item.label for o in outcomes if o.agrees)
    lines = ["| label | gold | predicted | TP | FP | FN | precision | recall |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for lab in Label:
        if not gold[lab] and not pred[lab]:
            continue
        t = tp[lab]
        lines.append(f"| {lab.value} | {gold[lab]} | {pred[lab]} | {t} | {pred[lab] - t} | "
                     f"{gold[lab] - t} | {_pct(t, pred[lab])} | {_pct(t, gold[lab])} |")
    return lines


def _source_kind(src: str) -> str:
    """Group sources for the table: drop the court finding, dates and
    parentheticals, number -> N."""
    src = src.split(COURT_FINDING_SEP)[0]
    src = re.sub(r"\s*\d{4}-\d{2}-\d{2}|\s*\([^)]*\d[^)]*\)$", "", src)
    return re.sub(r"\d+", "N", src)


def render_report(outcomes: list[Outcome]) -> str:
    n = len(outcomes)
    agree = sum(o.agrees for o in outcomes)
    no_ev = sum(o.resolution is None for o in outcomes)
    hollow = sum(o.agrees and o.resolution is None for o in outcomes)
    weak = Counter(o.item.split.value for o in outcomes if o.item.label_strength == WEAK)
    weak_txt = ", ".join(f"{c} {s}" for s, c in sorted(weak.items())) or "none"
    L = ["# CiteBench-IN verifier eval report", "",
         "Generated by `python -m citebench.runner` from the CSVs in this repo "
         "(labeller: `RuleLabeller`).", "",
         LIMITATION, "",
         f"Overall: {agree}/{n} agree ({_pct(agree, n)}); {no_ev} items have no usable "
         f"recorded evidence and are labelled UNVERIFIABLE ({hollow} of those agree only "
         "because their gold label is UNVERIFIABLE too).", "",
         SPOT_CHECK, "",
         f"Weak labels (`label_strength = weak`): {sum(weak.values())} items ({weak_txt}). "
         "Each is a FAKE_INVENTED item whose citation is in a reporter the corpus does not "
         "index (SCC, SCC OnLine, AIR), so the corpus cannot disprove it; its label rests on "
         "construction.", "",
         "## By split", "",
         "| split | items | evidence used | agree | disagree | agreement |",
         "|---|---:|---:|---:|---:|---:|"]
    for split in Split:
        os_ = [o for o in outcomes if o.item.split is split]
        a = sum(o.agrees for o in os_)
        ev = sum(o.resolution is not None for o in os_)
        L.append(f"| {split.value} | {len(os_)} | {ev} | {a} | {len(os_) - a} | {_pct(a, len(os_))} |")

    L += ["", "## By label", "",
          "Gold label vs label from recorded evidence. FP/FN are per label "
          "(one disagreement is an FN for its gold label and an FP for its predicted label).", ""]
    for split in Split:
        os_ = [o for o in outcomes if o.item.split is split]
        L += [f"### {split.value}", "", *_label_table(os_), ""]
    L += ["### all splits", "", *_label_table(outcomes), ""]

    srcs = Counter((o.item.split.value, _source_kind(o.source)) for o in outcomes)
    L += ["## Evidence sources", "", "| split | recorded source | items |", "|---|---|---:|"]
    L += [f"| {s} | {_cell(src)} | {c} |" for (s, src), c in sorted(srcs.items())]

    court = [o for o in outcomes if o.item.split is Split.COURT_DOCUMENTED]
    L += ["", f"## Court-documented items ({len(court)})", "",
          "Every court-documented item with the evidence its label rests on: the recorded "
          "lookup and the court's own finding.", "",
          "| item | gold | from evidence | recorded source |", "|---|---|---|---|"]
    L += [f"| {o.item.item_id} | {o.item.label.value} | {o.decision.label.value} | "
          f"{_cell(o.source)} |" for o in court]

    dis = [o for o in outcomes if not o.agrees]
    L += ["", f"## Disagreements ({len(dis)})", "",
          "Every item whose label from recorded evidence differs from its gold label.", "",
          "| item | split | gold | from evidence | reason | recorded source |",
          "|---|---|---|---|---|---|"]
    L += [f"| {o.item.item_id} | {o.item.split.value} | {o.item.label.value} | "
          f"{o.decision.label.value} | {_cell(o.decision.reason)} | {_cell(o.source)} |"
          for o in dis]
    return "\n".join(L) + "\n"


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--out", help=f"report path (default: <data-dir>/{DEFAULT_REPORT}; '-' for stdout)")
    args = ap.parse_args(list(argv) if argv is not None else None)
    report = render_report(run(args.data_dir))
    if args.out == "-":
        sys.stdout.write(report)
        return 0
    out = Path(args.out) if args.out else Path(args.data_dir) / DEFAULT_REPORT
    out.write_text(report, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
