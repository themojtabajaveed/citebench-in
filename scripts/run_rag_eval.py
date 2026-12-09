"""RAG eval: grounded verdicts for every benchmark item that names a paragraph.

For each such item: the resolver finds the case in the metadata indexes
(same inputs as ``scripts/run_live_eval.py``), the judgment PDF named by the
SC record's ``path`` is fetched from the public S3 mirror (cached), converted
to text, cut into numbered paragraphs, ranked against the cited proposition
with BM25, and ``citebench.rag.ground`` composes the extractive verdict.

The report gives retrieval hit rates (right case, right paragraph), the
support grade against the recorded T4 grades, agreement with the gold
labels, and the failure modes with their counts.

    python -m scripts.run_rag_eval --sc sc.jsonl --out citebench-in_rag_eval_report.md

PDFs and their text are cached under ``--cache-dir`` (default ``.rag_cache/``,
gitignored), so a rerun fetches nothing. ``--offline`` never touches the
network: an item whose PDF is not cached counts as not fetchable.

PDF to text: ``pdftotext`` (poppler) when on PATH, else ``pypdf`` when
installed. Standard library otherwise.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from citebench.dataset import DEFAULT_DATA_DIR, Item, Split, load_all, load_split
from citebench.labeller import Label, Support
from citebench.parser import parse_citation
from citebench.rag import (
    PARTIAL_COVERAGE, SUPPORTS_COVERAGE, GroundedVerdict, chunk_paragraphs, ground,
    judgment_pdf_url, proposition_of,
)
from citebench.resolver import MetadataIndex, Resolver, ResolveResult, tok
from citebench.runner import _cell, _label_table, _pct

DEFAULT_REPORT = "citebench-in_rag_eval_report.md"
DEFAULT_CACHE = ".rag_cache"
USER_AGENT = "citebench-rag-eval/0.1"
FETCH_DELAY = 1.0   # seconds between network fetches: be polite to the mirror

_GRADE = re.compile(r"\bSupport grade: (SUPPORTS|PARTIAL|DOES_NOT_SUPPORT)\b")
_QUOTE = re.compile(r'^Para (\d+) text \(official S3 PDF\): "(.*?)"\. Support grade:', re.S)


# --- judgment text: fetch, cache, extract -----------------------------------------

class TextSource:
    """Judgment text by PDF URL, cached on disk as PDF and as text."""

    def __init__(self, cache_dir: Path | str = DEFAULT_CACHE, offline: bool = False,
                 fetch: Callable[[str], bytes] | None = None,
                 to_text: Callable[[Path], str] | None = None, delay: float = FETCH_DELAY):
        self.dir = Path(cache_dir)
        self.offline = offline
        self._fetch = fetch or _http_get
        self._to_text = to_text or pdf_to_text
        self.delay = delay
        self.fetched = 0
        self._last = 0.0

    def text(self, url: str) -> str:
        name = url.rsplit("/", 1)[-1]
        txt = self.dir / "txt" / (name[:-4] + ".txt")
        if txt.exists():
            return txt.read_text(encoding="utf-8")
        pdf = self.dir / "pdf" / name
        if not pdf.exists():
            if self.offline:
                raise FileNotFoundError(f"not cached (offline): {name}")
            wait = self._last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            data = self._fetch(url)
            self._last = time.monotonic()
            self.fetched += 1
            if not data.startswith(b"%PDF"):
                raise ValueError(f"not a PDF: {url}")
            pdf.parent.mkdir(parents=True, exist_ok=True)
            pdf.write_bytes(data)
        text = self._to_text(pdf)
        txt.parent.mkdir(parents=True, exist_ok=True)
        txt.write_text(text, encoding="utf-8")
        return text


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def pdf_to_text(pdf: Path) -> str:
    """pdftotext (reading order, pages split by form feed), else pypdf."""
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                             capture_output=True, check=True)
        return out.stdout.decode("utf-8", "replace")
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("PDF to text needs pdftotext (poppler-utils) or "
                           "pypdf (python -m pip install pypdf)") from None
    return "\f".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)


# --- per item ----------------------------------------------------------------------

@dataclass(frozen=True)
class RagOutcome:
    item: Item
    result: ResolveResult
    gold_citation: str | None       # citation (text) of the judgment the item really cites
    verdict: GroundedVerdict
    url: str | None
    error: str = ""                 # why the judgment text was not retrieved
    recorded_line: bool | None = None  # the text has an "N." line for recorded actual_max_para

    @property
    def decision(self):
        return self.verdict.decision

    @property
    def agrees(self) -> bool:
        return self.decision.label is self.item.label

    @property
    def fetchable(self) -> bool:
        return self.verdict.max_para is not None

    @property
    def right_case(self) -> bool:
        rec = self.result.record
        if rec is None or not self.gold_citation:
            return False
        gold = parse_citation(self.gold_citation).key
        return gold is not None and gold in rec.keys() and self.result.name_agrees is True

    @property
    def gold_grade(self) -> Support | None:
        m = _GRADE.findall(self.item.row.get("evidence") or "")
        return Support(m[0]) if len(m) == 1 else None

    @property
    def recorded_quote(self) -> str | None:
        """The cited paragraph's text as recorded by the manual read (T4 items)."""
        m = _QUOTE.match(self.item.row.get("evidence") or "")
        return m.group(2) if m and int(m.group(1)) == self.verdict.cited_para else None

    @property
    def quote_found(self) -> bool | None:
        """The recorded paragraph text is a contiguous run of the retrieved one
        (compared as lower-case alphanumeric tokens)."""
        q = self.recorded_quote
        if q is None:
            return None
        if self.verdict.cited is None:
            return False
        return f" {' '.join(tok(q))} " in f" {' '.join(tok(self.verdict.cited.text))} "

    @property
    def para_rank(self) -> int | None:
        """1-based BM25 rank of the cited paragraph for the proposition."""
        for i, (c, _) in enumerate(self.verdict.ranked, 1):
            if c.para == self.verdict.cited_para:
                return i
        return None

    @property
    def existence_right(self) -> bool | None:
        """Para-exists decision vs the recorded paragraph count."""
        v, recorded = self.verdict, self.item.actual_max_para
        if v.max_para is None or recorded is None or v.cited_para is None:
            return None
        return (v.cited_para <= v.max_para) == (v.cited_para <= recorded)


def gold_citations(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, str]:
    """Real-candidate item id -> its citation (the base judgment of T3/T4 items)."""
    return {it.item_id: it.row.get("citation", "")
            for it in load_split(Split.REAL_CANDIDATE, data_dir) if it.row.get("citation")}


def paragraph_items(data_dir: Path | str = DEFAULT_DATA_DIR) -> list[Item]:
    return [it for it in load_all(data_dir) if it.cited_para is not None]


def run(sc_index: MetadataIndex, hc_indexes: Iterable[MetadataIndex] = (),
        data_dir: Path | str = DEFAULT_DATA_DIR, source: TextSource | None = None,
        log: Callable[[str], None] = lambda _m: None) -> list[RagOutcome]:
    resolver = Resolver(sc_index, *hc_indexes)
    source = source or TextSource()
    golds = gold_citations(data_dir)
    out = []
    for item in paragraph_items(data_dir):
        result = resolver.resolve(item.parse())
        # A T3/T4 item cites its base judgment; a v0.1 wrong-para item cites the
        # judgment its own (correct) citation names.
        gold = golds.get(item.base_item or "") or item.text
        url = judgment_pdf_url(result.record) if result.record else None
        chunks, err, rec_line = None, "", None
        if result.record is None:
            err = "case not resolved"
        elif url is None:
            err = "record has no judgment PDF path"
        else:
            try:
                text = source.text(url)
                chunks = chunk_paragraphs(text)
                if item.actual_max_para is not None:
                    rec_line = bool(re.search(rf"^\s*{item.actual_max_para}\.(?:\s|$)", text, re.M))
                if not chunks:
                    chunks, err = None, "no numbered paragraphs found in the text"
            except Exception as e:  # network, HTTP, PDF and cache errors alike
                err = f"{type(e).__name__}: {e}"
        verdict = ground(result, chunks, cited_para=item.cited_para,
                         proposition=proposition_of(item.text))
        out.append(RagOutcome(item, result, gold, verdict, url, err, rec_line))
        log(f"{item.item_id}: {verdict.decision.label.value}{' (' + err + ')' if err else ''}")
    return out


# --- failure modes -----------------------------------------------------------------

def failure_mode(o: RagOutcome) -> str | None:
    """The stage at which an item went wrong, or None if nothing did."""
    if not o.fetchable:
        return f"judgment text not retrieved ({o.error.split(':')[0]})"
    if not o.right_case:
        return "wrong case retrieved"
    if o.existence_right is False:
        return "paragraph count wrong (chunking)"
    if o.quote_found is False:
        return "cited paragraph text differs from the recorded read (chunking)"
    g, s = o.gold_grade, o.verdict.support
    if g is not None and s is not None and s.support is not g:
        if s.support is Support.SUPPORTS:
            return f"support over-read: {g.value} judged SUPPORTS"
        if g is Support.SUPPORTS:
            return f"support under-read: SUPPORTS judged {s.support.value}"
        return f"support sub-grade: {g.value} judged {s.support.value}"
    if not o.agrees:
        return "label disagrees"
    return None


# --- report ------------------------------------------------------------------------

NOTE = (
    "**Grounded retrieval run.** Each item that names a paragraph is resolved to a case "
    "with the metadata resolver, its judgment PDF is fetched from the public S3 mirror "
    "(`data/pdf/year=<year>/english/<path>_EN.pdf`, `path` from the SC metadata), converted "
    "with pdftotext, cut into the judgment's own numbered paragraphs, and ranked against the "
    "cited proposition with the resolver's BM25. The verdict is extractive: the "
    "`RuleLabeller` label, the cited paragraph quoted verbatim with its number, and a "
    "lexical support judgment. No language model is called."
)


def _frac(n: int, d: int) -> str:
    return f"{n}/{d} ({_pct(n, d)})"


def _item_num(o: RagOutcome) -> int:
    """Numeric suffix of an item id like CBIN-S-285."""
    return int(o.item.item_id.rsplit("-", 1)[-1])


def _grade_summary(heading: str, graded: list[RagOutcome]) -> list[str]:
    """Confusion matrix and accuracy line for a slice of graded items."""
    exact = sum(o.verdict.support.support is o.gold_grade for o in graded)
    svn = sum((o.verdict.support.support is Support.SUPPORTS) == (o.gold_grade is Support.SUPPORTS) for o in graded)
    L = [f"### {heading}", "",
         f"Exact grade: {_frac(exact, len(graded))}. "
         f"Supported vs not: {_frac(svn, len(graded))}.", "",
         "| gold \\ judged | " + " | ".join(s.value for s in Support) + " |",
         "|---|" + "---:|" * len(Support)]
    for g in Support:
        row = [sum(o.gold_grade is g and o.verdict.support.support is s for o in graded) for s in Support]
        L.append(f"| {g.value} | " + " | ".join(map(str, row)) + " |")
    return L


def render_report(outcomes: list[RagOutcome], indexes: list[tuple[str, MetadataIndex]],
                  fetched: int = 0) -> str:
    n = len(outcomes)
    ok = [o for o in outcomes if o.fetchable]
    prop = [o for o in ok if o.verdict.proposition]
    L = ["# CiteBench-IN RAG eval report", "",
         "Generated by `python -m scripts.run_rag_eval` from the CSVs in this repo "
         "(resolver: `Resolver`, chunks: `citebench.rag.chunk_paragraphs`, "
         "labeller: `RuleLabeller`).", "", NOTE, "",
         "| index | file | records |", "|---|---|---:|"]
    L += [f"| {idx.name} | {_cell(path)} | {len(idx)} |" for path, idx in indexes]
    pdfs = len({o.url for o in ok})
    L += ["", f"Items that name a paragraph: {n}. Judgment text retrieved: "
              f"{_frac(len(ok), n)}, from {pdfs} distinct judgment PDFs ({fetched} fetched from "
              "the mirror in this run, the rest from the local cache). All metrics below are "
              "over the items with text unless stated.", ""]
    miss = [o for o in outcomes if not o.fetchable]
    if miss:
        L += ["Not retrieved:", "", "| item | reason |", "|---|---|"]
        L += [f"| {o.item.item_id} | {_cell(o.error)} |" for o in miss]
        L.append("")

    exist = [o for o in ok if o.existence_right is not None]
    counted = [o for o in ok if o.item.actual_max_para is not None]
    exact = sum(o.verdict.max_para == o.item.actual_max_para for o in counted)
    ranks = [o.para_rank for o in prop]
    quotes = [o for o in prop if o.quote_found is not None]
    L += ["## Retrieval", "",
          "| measure | result |", "|---|---:|",
          f"| right case (resolver record is the cited judgment, name agrees) | "
          f"{_frac(sum(o.right_case for o in ok), len(ok))} |",
          f"| right paragraph decision (cited para exists ⇔ it exists per the recorded count) | "
          f"{_frac(sum(bool(o.existence_right) for o in exist), len(exist))} |",
          f"| paragraph count equals the recorded `actual_max_para` | "
          f"{_frac(exact, len(counted))} |",
          f"| cited paragraph is BM25 top-1 for the proposition | "
          f"{_frac(sum(r == 1 for r in ranks), len(prop))} |",
          f"| cited paragraph in BM25 top-3 | {_frac(sum(r is not None and r <= 3 for r in ranks), len(prop))} |",
          f"| retrieved paragraph contains the recorded paragraph text verbatim | "
          f"{_frac(sum(bool(o.quote_found) for o in quotes), len(quotes))} |",
          ""]

    off: dict[str, RagOutcome] = {}
    for o in counted:
        if o.verdict.max_para != o.item.actual_max_para:
            off.setdefault(o.url or "", o)
    L += ["### Paragraph counts that differ from the recorded `actual_max_para`", "",
          f"{len(off)} judgments. Where the recorded number does occur as an \"N.\" line, "
          "it sits outside the judgment's own run of paragraph numbers (a quoted statute "
          "section or a quoted paragraph of another judgment); where it does not occur, the "
          "text has no paragraph of that number at all. " + (
              "For every item of these judgments the cited paragraph is on the same side of "
              "both counts, so the paragraph decision and the gold label stand."
              if all(x.existence_right for x in counted if x.url in off) else
              "For some items the cited paragraph falls between the two counts: see the "
              "failure modes."), "",
          "| judgment | items | chunker | recorded | recorded number in the text as \"N.\" |",
          "|---|---|---:|---:|---|"]
    for url, o in sorted(off.items(), key=lambda kv: kv[1].item.item_id):
        ids = ", ".join(x.item.item_id for x in counted if x.url == url)
        L.append(f"| {url.rsplit('/', 1)[-1]} | {ids} | {o.verdict.max_para} | "
                 f"{o.item.actual_max_para} | {'yes, out of sequence' if o.recorded_line else 'no'} |")
    L.append("")

    graded = [o for o in prop if o.gold_grade and o.verdict.support]

    # Split into DEV (batch 7: S-284..S-298) and HELD-OUT (batch 13: S-528..S-551).
    dev = [o for o in graded if 284 <= _item_num(o) <= 298]
    held = [o for o in graded if 528 <= _item_num(o) <= 551]

    L += ["## Groundedness against the T4 support grades", "",
          f"Support judged on the cited paragraph by `judge_support` (content-word coverage "
          f"≥ {SUPPORTS_COVERAGE:.0%} for SUPPORTS, < {PARTIAL_COVERAGE:.0%} or a negation "
          "mismatch for DOES_NOT_SUPPORT, else PARTIAL) against the grade recorded by the "
          "manual paragraph read.", ""]
    L += _grade_summary("All T4 items", graded)
    if dev:
        L += ["", *_grade_summary("DEV (batch 7, S-284 .. S-298)", dev)]
    if held:
        L += ["", *_grade_summary("HELD-OUT (batch 13, S-528 .. S-551)", held)]
    L += ["", "| item | set | gold | judged | coverage | cited ¶ BM25 rank | reason |",
          "|---|---|---|---|---:|---:|---|"]
    for o in graded:
        s = o.verdict.support
        tag = "DEV" if o in dev else ("HELD" if o in held else "")
        L.append(f"| {o.item.item_id} | {tag} | {o.gold_grade.value} | {s.support.value} | "
                 f"{s.coverage:.0%} | {o.para_rank or '-'} | {_cell(s.reason)} |")

    L += ["", "## Agreement with gold labels", "",
          f"Over items with text: {_frac(sum(o.agrees for o in ok), len(ok))}. "
          f"Over all {n} items (no text ⇒ UNVERIFIABLE): {_frac(sum(o.agrees for o in outcomes), n)}.", "",
          *_label_table(ok), ""]

    modes = Counter(failure_mode(o) for o in outcomes)
    clean = modes.pop(None, 0)
    L += ["## Failure modes", "",
          f"First stage at which each item went wrong; {clean} of {n} items went through "
          "every stage right.", "", "| failure mode | items |", "|---|---:|"]
    L += [f"| {_cell(m)} | {c} |" for m, c in modes.most_common()]
    L += ["", "| item | gold | RAG | failure mode | detail |", "|---|---|---|---|---|"]
    for o in outcomes:
        m = failure_mode(o)
        if m:
            v = o.verdict
            detail = (f"chunker {v.max_para} paras, recorded {o.item.actual_max_para}"
                      if "count" in m else
                      f"{v.support.support.value}: {v.support.reason}" if m.startswith("support")
                      else o.decision.reason)
            L.append(f"| {o.item.item_id} | {o.item.label.value} | {o.decision.label.value} | "
                     f"{_cell(m)} | {_cell(detail)} |")

    L += ["", "## Grounded verdicts (items with a proposition)", ""]
    for o in prop:
        L += [f"### {o.item.item_id} (gold {o.item.label.value})", "", "```text",
              o.verdict.render(), "```", ""]
    return "\n".join(L).rstrip() + "\n"


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sc", required=True, help="Supreme Court index (JSONL, with path)")
    ap.add_argument("--hc", action="append", default=[], help="High Court index (JSONL); repeatable")
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--cache-dir", default=DEFAULT_CACHE, help=f"PDF/text cache (default {DEFAULT_CACHE})")
    ap.add_argument("--offline", action="store_true", help="use the cache only; never fetch")
    ap.add_argument("--out", default=DEFAULT_REPORT, help="report path ('-' for stdout)")
    args = ap.parse_args(list(argv) if argv is not None else None)

    paths = [args.sc, *args.hc]
    try:
        indexes = [MetadataIndex.from_jsonl(p) for p in paths]
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    source = TextSource(args.cache_dir, offline=args.offline)
    outcomes = run(indexes[0], indexes[1:], args.data_dir, source,
                   log=lambda m: print(m, file=sys.stderr))
    report = render_report(outcomes, [(Path(p).name, idx) for p, idx in zip(paths, indexes)],
                           source.fetched)
    if args.out == "-":
        sys.stdout.write(report)
        return 0
    Path(args.out).write_text(report, encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
