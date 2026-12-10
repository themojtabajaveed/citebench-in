"""Live eval tests: real repo CSVs resolved against tiny indexes (no network)."""
import csv
from pathlib import Path

import pytest

from citebench.dataset import Split
from citebench.labeller import Label
from citebench.resolver import MetadataIndex
from scripts.export_index import export
from scripts.run_live_eval import LIVE_NOTE, PARA_NOTE, main, render_report, run, top_candidate

FIX = Path(__file__).parent / "fixtures"
SC = MetadataIndex.from_jsonl(FIX / "sc_index.jsonl")
HC = MetadataIndex.from_jsonl(FIX / "hc_index.jsonl")
OUTCOMES = run(SC, [HC])
BY_ID = {o.item.item_id: o for o in OUTCOMES}
REPORT = render_report(OUTCOMES, [("sc_index.jsonl", SC), ("hc_index.jsonl", HC)])


def write_hc_csv(path):
    """Two Delhi HC rows in the HC metadata CSV form (CBIN-DH-001 and -003)."""
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["case_number", "parties", "decision_date", "cnr"])
        w.writerow(["W.P.(CRL)/3243/2024",
                    "W.P.(CRL)/3243/2024 of ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR.",
                    "2024-11-29 00:00:00", "DLHC010710452024"])
        w.writerow(["CRL.M.C./9181/2023",
                    "CRL.M.C./9181/2023 of HARJEET SINGH & ORS. Vs THE STATE GOVT. OF NCT OF DELHI AND ANR.",
                    "2024-02-08 00:00:00", "DLHC010523432023"])
    return path


def test_runs_every_item():
    assert len(OUTCOMES) == 767
    assert {o.item.split for o in OUTCOMES} == set(Split)


@pytest.mark.parametrize("item_id,label,matched_by", [
    ("CBIN-R-001", Label.REAL_OK, "citation"),          # [2024] 3 S.C.R. 417, own name
    ("CBIN-S-254", Label.REAL_OK, "citation"),          # same judgment as 2024 INSC 209
    ("CBIN-S-181", Label.FAKE_WRONG_CASE, "citation"),  # Yash Raj name on ADR's citation
    ("CBIN-DH-001", Label.REAL_OK, "citation"),         # Delhi HC order by CNR
    ("CBIN-S-272", Label.REAL_OK, "name"),              # "Amutha v. ...", empty citation
    ("CBIN-S-231", Label.UNVERIFIABLE, "citation"),     # para 53 cited: not checked live
])
def test_known_items_resolve_to_expected_label(item_id, label, matched_by):
    o = BY_ID[item_id]
    assert o.decision.label is label, o.decision.reason
    assert o.result.matched_by == matched_by


def test_wrong_para_is_never_predicted():
    assert not any(o.decision.label is Label.REAL_WRONG_PARA for o in OUTCOMES)
    assert BY_ID["CBIN-S-231"].decision.reason == "para 53 cited but not checked"


def test_report_header_states_live_and_paragraph_limits():
    assert REPORT.startswith("# CiteBench-IN live resolver eval report")
    assert LIVE_NOTE in REPORT and PARA_NOTE in REPORT
    assert "replays the evidence recorded in the CSVs" in LIVE_NOTE
    assert "Paragraph existence is not checked" in PARA_NOTE
    for heading in ("## Indexes", "## By split", "## By label", "## Disagreements"):
        assert heading in REPORT
    for split in Split:
        assert f"### {split.value}" in REPORT
    assert "| sc_index | sc_index.jsonl | 14 |" in REPORT


def test_every_disagreement_is_listed_with_top_candidate():
    dis = [o for o in OUTCOMES if not o.agrees]
    assert dis and f"## Disagreements ({len(dis)})" in REPORT
    for o in dis:
        cand, score = top_candidate(o.result)
        row = next(line for line in REPORT.splitlines() if line.startswith(f"| {o.item.item_id} |"))
        assert f"| {o.item.label.value} | {o.decision.label.value} |" in row
        assert f" | {score} | " in row


def test_top_candidate_cells():
    o = BY_ID["CBIN-S-231"]  # matched: the record itself
    cand, score = top_candidate(o.result)
    assert cand == "PARVIN KUMAR JAIN versus ANJU JAIN (SC; [2024] 12 S.C.R. 543)"
    assert score == f"{o.result.score:.2f}"
    miss = next(o for o in OUTCOMES if o.result.record is None and o.result.candidates)
    rec, s = miss.result.candidates[0]  # a miss: the best BM25 hit
    assert top_candidate(miss.result) == (f"{rec.title} ({rec.court}; {rec.citation or rec.case_id})",
                                          f"{s:.2f}")
    bare = next(o for o in OUTCOMES if o.result.record is None and not o.result.candidates)
    assert top_candidate(bare.result) == ("(none)", "-")


def test_one_index_cannot_reach_fake_invented():
    outcomes = run(SC)
    assert not any(o.decision.label is Label.FAKE_INVENTED for o in outcomes)
    report = render_report(outcomes, [("sc_index.jsonl", SC)])
    assert "Only 1 index given" in report


def test_cli_with_exported_hc_index(tmp_path, capsys):
    hc = tmp_path / "hc_delhi.jsonl"
    export([write_hc_csv(tmp_path / "delhi.csv")], "HC-Delhi", hc)
    out = tmp_path / "live.md"
    # No Bombay index here: the run must be told that is intended.
    assert main(["--sc", str(FIX / "sc_index.jsonl"), "--hc", str(hc), "--out", str(out),
                 "--allow-missing-court", "HC-Bombay"]) == 0
    assert f"wrote {out}" in capsys.readouterr().out
    report = out.read_text(encoding="utf-8")
    assert "| hc_delhi | hc_delhi.jsonl | 2 |" in report
    # DH-001 is in the exported index, DH-002 (UV Asset) is not, so it shows up as a miss.
    assert "| CBIN-DH-001 |" not in report
    assert "| CBIN-DH-002 | real_candidate | REAL_OK | FAKE_INVENTED | miss |" in report


def test_cli_stdout_and_bad_index(tmp_path, capsys):
    assert main(["--sc", str(FIX / "sc_index.jsonl"), "--out", "-",
                 "--allow-missing-court", "HC-Delhi", "--allow-missing-court", "HC-Bombay"]) == 0
    assert capsys.readouterr().out.startswith("# CiteBench-IN live resolver eval report")
    assert main(["--sc", str(tmp_path / "missing.jsonl"), "--out", "-"]) == 2
    assert "error:" in capsys.readouterr().err
