"""Runner tests on the real CSVs in the repo (no network)."""
import dataclasses
import re
from pathlib import Path

import pytest

from citebench.dataset import DEFAULT_DATA_DIR, STANDARD, Split
from citebench.labeller import Label, Resolution, Support
from citebench.runner import (
    COURT_FINDING_SEP, DEFAULT_REPORT, LIMITATION, SPOT_CHECK, main, recorded_resolution,
    render_report, run,
)

OUTCOMES = run()
BY_ID = {o.item.item_id: o for o in OUTCOMES}
REPORT = render_report(OUTCOMES)


def test_runs_every_item():
    assert len(OUTCOMES) == 767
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
    assert len(batches) == 491
    bad = {o.item.item_id: o for o in batches if not o.agrees}
    assert set(bad) == {"CBIN-S-272"}  # empty case_id, see test_dataset
    assert bad["CBIN-S-272"].source.endswith("evidence names no case_id")
    assert bad["CBIN-S-272"].decision.reason == "no usable recorded evidence"
    assert not any("unrecognised verification method" in o.source for o in OUTCOMES)


def _by_method(method):
    return [o for o in OUTCOMES if o.item.split is Split.SYNTHETIC
            and (o.item.row.get("verification") or "").startswith(method)]


def test_name_citation_lookup_is_two_failed_lookups():
    # T1 batches 8 and 12: misses in SC metadata (name and SCR citation column) and in
    # Bombay/Delhi HC metadata = two independent lookups -> FAKE_INVENTED.
    t1 = _by_method("name+citation lookup")
    files = {o.item.source_file for o in t1}
    assert files == {"citebench-in_perturbation_batch8_v0.1.csv",
                     "citebench-in_perturbation_batch12_v0.1.csv"}
    assert len(t1) == sum(1 for o in OUTCOMES if o.item.source_file in files)
    for o in t1:
        assert o.resolution == Resolution(matched=False, failed_lookups=2), o.item.item_id
        assert o.item.label is o.decision.label is Label.FAKE_INVENTED, o.item.item_id
        # Invented SCR citations: the corpus can disprove them, so the label is not weak.
        assert o.item.parse().reporter == "SCR" and o.item.label_strength == STANDARD


def test_name_citation_lookup_needs_the_citation_miss():
    o = _by_method("name+citation lookup")[0]
    ev = o.item.row["evidence"].replace("absent from the SC corpus citation column", "checked")
    item = dataclasses.replace(o.item, row={**o.item.row, "evidence": ev})
    res, src = recorded_resolution(item, {})
    assert res is None and src.endswith("evidence does not record the citation miss")


def test_manual_paragraph_read_grades_the_proposition():
    # T4 batch 7: the quoted paragraph's support grade decides REAL_OK vs UNSUPPORTED.
    t4 = _by_method("manual paragraph read")
    assert len(t4) == sum(1 for o in OUTCOMES
                          if o.item.source_file in ("citebench-in_perturbation_batch7_v0.1.csv",
                                                    "citebench-in_perturbation_batch13_v0.1.csv"))
    for o in t4:
        [grade] = re.findall(r"Support grade: (\w+)", o.item.row["evidence"])
        r = o.resolution
        assert r.proposition_given and r.support is Support(grade), o.item.item_id
        assert r.cited_para == o.item.cited_para and r.para_exists is True
        want = Label.REAL_OK if grade == "SUPPORTS" else Label.UNSUPPORTED
        assert o.item.label is o.decision.label is want, o.item.item_id
        assert o.decision.support is r.support


@pytest.mark.parametrize("change,reason", [
    (lambda ev: ev.replace("Support grade: ", ""), "exactly one support grade"),
    (lambda ev: ev + " Support grade: PARTIAL", "exactly one support grade"),
    (lambda ev: ev.replace("Para 7 text", "Para 8 text", 1), "does not quote the cited paragraph"),
])
def test_manual_paragraph_read_refuses_unclear_evidence(change, reason):
    o = BY_ID["CBIN-S-284"]  # para 7, SUPPORTS
    item = dataclasses.replace(o.item, row={**o.item.row, "evidence": change(o.item.row["evidence"])})
    res, src = recorded_resolution(item, {})
    assert res is None and reason in src


def test_unknown_verification_method_is_refused():
    o = BY_ID["CBIN-S-284"]
    item = dataclasses.replace(o.item, row={**o.item.row, "verification": "vibe check 2026-12-08"})
    assert recorded_resolution(item, {}) == (
        None, "unrecognised verification method: vibe check 2026-12-08")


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
    # 170 before batches 7/8/12 were parsed (milestone 6), less their 115 items.
    assert sum(not o.agrees for o in OUTCOMES) == 55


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
