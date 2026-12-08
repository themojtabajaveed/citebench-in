"""Runner tests on the real CSVs in the repo (no network)."""
from pathlib import Path

import pytest

from citebench.dataset import DEFAULT_DATA_DIR, Split
from citebench.labeller import Label
from citebench.runner import DEFAULT_REPORT, LIMITATION, main, render_report, run

OUTCOMES = run()
BY_ID = {o.item.item_id: o for o in OUTCOMES}
REPORT = render_report(OUTCOMES)


def test_runs_every_item():
    assert len(OUTCOMES) == 499
    assert {o.item.split for o in OUTCOMES} == set(Split)


def test_report_states_the_limitation_and_sections():
    assert LIMITATION in REPORT
    for heading in ("## By split", "## By label", "## Evidence sources", "## Disagreements"):
        assert heading in REPORT
    for split in Split:
        assert f"### {split.value}" in REPORT


def test_every_disagreement_is_listed():
    dis = [o for o in OUTCOMES if not o.agrees]
    assert f"## Disagreements ({len(dis)})" in REPORT
    for o in dis:
        assert f"| {o.item.item_id} | {o.item.split.value} | {o.item.label.value} | " \
               f"{o.decision.label.value} |" in REPORT


def test_perturbation_batches_are_fully_supported_by_their_evidence():
    batches = [o for o in OUTCOMES if o.item.source_file.startswith("citebench-in_perturbation")]
    assert len(batches) == 223
    bad = {o.item.item_id: o.decision.reason for o in batches if not o.agrees}
    assert bad == {"CBIN-S-272": "no usable recorded evidence"}  # empty case_id, see test_dataset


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
