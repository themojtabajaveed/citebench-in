"""Runner tests on the real CSVs in the repo (no network)."""
from pathlib import Path

import pytest

from citebench.dataset import DEFAULT_DATA_DIR, Split
from citebench.labeller import Label
from citebench.runner import (
    COURT_FINDING_SEP, DEFAULT_REPORT, LIMITATION, SPOT_CHECK, main, render_report, run,
)

OUTCOMES = run()
BY_ID = {o.item.item_id: o for o in OUTCOMES}
REPORT = render_report(OUTCOMES)


def test_runs_every_item():
    assert len(OUTCOMES) == 743
    assert {o.item.split for o in OUTCOMES} == set(Split)


def test_report_states_the_limitation_and_sections():
    assert LIMITATION in REPORT and SPOT_CHECK in REPORT
    assert "20/25" in SPOT_CHECK
    assert "Weak labels (`label_strength = weak`): 130 items (130 synthetic)." in REPORT
    for heading in ("## By split", "## By label", "## Evidence sources",
                    "## Court-documented items (16)", "## Disagreements"):
        assert heading in REPORT
    for split in Split:
        assert f"### {split.value}" in REPORT


def test_every_disagreement_is_listed():
    dis = [o for o in OUTCOMES if not o.agrees]
    assert f"## Disagreements ({len(dis)})" in REPORT
    for o in dis:
        assert f"| {o.item.item_id} | {o.item.split.value} | {o.item.label.value} | " \
               f"{o.decision.label.value} |" in REPORT


def test_perturbation_batch_disagreements_are_pinned():
    batches = [o for o in OUTCOMES if o.item.source_file.startswith("citebench-in_perturbation")]
    assert len(batches) == 467
    bad = {o.item.item_id: o.source for o in batches if not o.agrees}
    assert all(o.decision.reason == "no usable recorded evidence" for o in batches if not o.agrees)
    assert bad.pop("CBIN-S-272").endswith("evidence names no case_id")  # empty case_id, see test_dataset
    # Batches 7-12 record two verification methods the runner does not parse yet:
    # T1 "name+citation lookup" (batches 8, 12) and T4 "manual paragraph read" (batch 7).
    unparsed = {"name+citation lookup": 100, "manual paragraph read": 15}
    for method, n in unparsed.items():
        ids = {i for i, src in bad.items() if f"unrecognised verification method: {method}" in src}
        assert len(ids) == n, method
    assert len(bad) == sum(unparsed.values())


def test_wrong_para_uses_recorded_actual_max_para():
    o = BY_ID["CBIN-S-231"]  # para 53 cited, judgment ends at 43
    assert o.resolution.cited_para == 53 and o.resolution.para_exists is False
    assert o.decision.label is Label.REAL_WRONG_PARA


def test_missing_evidence_is_unverifiable_not_guessed():
    no_ver = [o for o in OUTCOMES if o.item.source_file == "citebench-in_synthetic_fakes_v0.1.csv"
              and not o.item.row.get("verification")]
    assert len(no_ver) == 40
    assert all(o.resolution is None and o.decision.label is Label.UNVERIFIABLE for o in no_ver)


def test_court_items_need_two_lookups():
    # One SC-corpus title search is recorded; the pipeline asks for two.
    o = BY_ID["CBIN-F-007"]
    assert o.resolution.failed_lookups == 1 and o.decision.label is Label.UNVERIFIABLE
    assert BY_ID["CBIN-F-001"].decision.label is Label.FAKE_WRONG_CASE


def test_court_evidence_states_the_court_finding():
    # Spot-check misses F-001/002/003/013: the court's finding must be in the evidence
    # shown for every court-documented item, verbatim from the court_finding column.
    court = [o for o in OUTCOMES if o.item.split is Split.COURT_DOCUMENTED]
    assert len(court) == 16
    for o in court:
        finding = o.item.row["court_finding"].strip()
        assert finding and o.source.endswith(COURT_FINDING_SEP + finding), o.item.item_id
        assert f"| {o.item.item_id} | {o.item.label.value} | {o.decision.label.value} | " \
               f"{o.source.replace('|', chr(92) + '|')} |" in REPORT
    assert BY_ID["CBIN-F-001"].source == (
        "lookup evidence: CONFIRMED FAKE pairing; court finding: Wrong citation of an existing "
        "reported judgment (real case is M. Subramaniam v. S. Janaki, (2020) 16 SCC 728) plus "
        "non-existent paragraph")
    assert BY_ID["CBIN-F-003"].source == (
        "lookup evidence: CONFIRMED not the cited case; court finding: Non-existent citation")
    # Labels and disagreement counts are unchanged by the added text.
    assert sum(not o.agrees for o in court) == 14
    assert sum(not o.agrees for o in OUTCOMES) == 170


def test_main_writes_report(tmp_path, capsys):
    out = tmp_path / "report.md"
    assert main(["--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == REPORT


def test_committed_report_is_current():
    committed = Path(DEFAULT_DATA_DIR) / DEFAULT_REPORT
    if not committed.exists():
        pytest.skip("no committed report")
    assert committed.read_text(encoding="utf-8") == REPORT, \
        "stale report: run `python -m citebench.runner` and commit the result"
