"""citebench-in_heldout_eval_report.md: the hand-written held-out write-up stays tied to the data.

The held-out run needs judgment PDFs and metadata indexes that are not in the
repo, so this file cannot regenerate the report. It checks what can be checked
offline: every case ID exists, the held-out set is batch 13, gold columns match
the CSVs, judged grades match the committed RAG report (itself pinned by
``scripts/reproduce.py --rag-sc``), and every headline count follows from the
per-item tables. If one of these fails after a rule or data change, re-run the
held-out eval (report section 1) and update the report.
"""
import math
import re
from collections import Counter
from pathlib import Path

import pytest

from citebench.dataset import load_all
from citebench.rag import NEGATIONS, _negated
from citebench.resolver import tok

ROOT = Path(__file__).resolve().parent.parent
REPORT = (ROOT / "citebench-in_heldout_eval_report.md").read_text(encoding="utf-8")
RAG_REPORT = (ROOT / "citebench-in_rag_eval_report.md").read_text(encoding="utf-8")
ITEMS = {it.item_id: it for it in load_all()}
HELD_IDS = [f"CBIN-S-{n}" for n in range(528, 552)]
GRADE = re.compile(r"\bSupport grade: (SUPPORTS|PARTIAL|DOES_NOT_SUPPORT)\b")


def _section(start: str, end: str | None = None) -> str:
    body = REPORT.split(start, 1)[1]
    return body.split(end, 1)[0] if end else body


def _rows(text: str) -> list[list[str]]:
    return [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in text.splitlines() if line.startswith("| CBIN-")]


APPENDIX_A = _rows(_section("## Appendix A", "## Appendix B"))
APPENDIX_B = _rows(_section("## Appendix B"))
# Appendix A columns: item, judgment, gold label, gold grade, judged grade,
# pipeline label, coverage, rule, group.
A = {r[0]: r for r in APPENDIX_A}


def _gold_grade(item_id: str) -> str:
    (g,) = GRADE.findall(ITEMS[item_id].row["evidence"])
    return g


def _wilson(k: int, n: int, z: float = 1.96) -> str:
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return f"{100 * (c - h) / d:.0f}–{100 * (c + h) / d:.0f}%"


# --- identity ------------------------------------------------------------------------

def test_every_case_id_in_the_report_exists():
    cited = set(re.findall(r"CBIN-[A-Z]+-\d+", REPORT))
    short = {f"CBIN-{m}" for m in re.findall(r"\b((?:S|F|DH|BH|R)-\d{3})\b", REPORT)}
    missing = sorted((cited | short) - set(ITEMS))
    assert not missing, f"report cites case IDs that are not in the dataset: {missing}"


def test_held_out_set_is_batch_13():
    batch13 = {it.item_id for it in ITEMS.values()
               if it.source_file == "citebench-in_perturbation_batch13_v0.1.csv"}
    assert batch13 == set(HELD_IDS)
    assert [r[0] for r in APPENDIX_A] == HELD_IDS
    labels = Counter(ITEMS[i].label.value for i in HELD_IDS)
    assert labels == {"UNSUPPORTED": 14, "REAL_OK": 10}
    assert Counter(_gold_grade(i) for i in HELD_IDS) == {
        "SUPPORTS": 10, "PARTIAL": 11, "DOES_NOT_SUPPORT": 3}
    assert "14 UNSUPPORTED and 10 REAL_OK" in REPORT
    assert "10 SUPPORTS, 11 PARTIAL and 3 DOES_NOT_SUPPORT" in REPORT


# --- appendix A against the data and the committed RAG report -----------------------

@pytest.mark.parametrize("item_id", HELD_IDS)
def test_appendix_a_gold_columns_match_the_csv(item_id):
    row = A[item_id]
    assert row[2] == ITEMS[item_id].label.value
    assert row[3] == _gold_grade(item_id)


@pytest.mark.parametrize("item_id", HELD_IDS)
def test_appendix_a_judged_grade_matches_the_committed_rag_report(item_id):
    m = re.search(rf"^\| {item_id} \| HELD \| (\w+) \| (\w+) \| (\d+)% \|", RAG_REPORT, re.M)
    assert m, f"{item_id} missing from the RAG report's T4 table"
    gold, judged, cov = m.groups()
    row = A[item_id]
    assert (row[3], row[4], row[6]) == (gold, judged, f"{cov}%")
    # The pipeline label follows from the judged grade (RuleLabeller stage 4).
    assert row[5] == ("REAL_OK" if judged == "SUPPORTS" else "UNSUPPORTED")


# --- headline numbers follow from appendix A -----------------------------------------

def test_held_out_headline_counts():
    exact = sum(r[3] == r[4] for r in APPENDIX_A)
    svn = sum((r[3] == "SUPPORTS") == (r[4] == "SUPPORTS") for r in APPENDIX_A)
    agree = sum(r[2] == r[5] for r in APPENDIX_A)
    assert (exact, svn, agree) == (15, 19, 19)
    assert f"**15/24 (62%)**, 95% CI {_wilson(15, 24)}" in REPORT
    assert f"**19/24 (79%)**, {_wilson(19, 24)}" in REPORT
    assert f"12/15 (80%), {_wilson(12, 15)}" in REPORT
    assert f"14/15 (93%), {_wilson(14, 15)}" in REPORT

    def pr(label):
        tp = sum(r[2] == label and r[5] == label for r in APPENDIX_A)
        return tp, sum(r[5] == label for r in APPENDIX_A), sum(r[2] == label for r in APPENDIX_A)

    assert pr("UNSUPPORTED") == (13, 17, 14)
    assert pr("REAL_OK") == (6, 7, 10)
    assert "13/17 (76%) / 13/14 (93%)" in REPORT
    assert "6/7 (86%) / 6/10 (60%)" in REPORT


def test_held_out_confusion_matrix():
    grades = ("SUPPORTS", "PARTIAL", "DOES_NOT_SUPPORT")
    cm = Counter((r[3], r[4]) for r in APPENDIX_A)
    for g in grades:
        n = sum(cm[g, j] for j in grades)
        cells = " | ".join(str(cm[g, j]) for j in grades)
        assert f"| {g} ({n}) | {cells} |" in REPORT


def test_held_out_error_groups_cover_exactly_the_grade_errors():
    wrong = {r[0] for r in APPENDIX_A if r[3] != r[4]}
    grouped = {r[0] for r in APPENDIX_A if re.fullmatch(r"H\d", r[8])}
    assert wrong == grouped and len(wrong) == 9
    label_errors = {r[0] for r in APPENDIX_A if r[2] != r[5]}
    assert label_errors == {"CBIN-S-528", "CBIN-S-533", "CBIN-S-538", "CBIN-S-541", "CBIN-S-542"}
    assert "| | **total** | **9** | **5** | | |" in REPORT
    wrong_reason = {r[0] for r in APPENDIX_A if "wrong trigger" in r[8]}
    assert wrong_reason == {"CBIN-S-535", "CBIN-S-539"}
    # 19 right labels, 5 reached by a rule that did not see the recorded distortion.
    rule_faithful = sum(r[2] == r[5] for r in APPENDIX_A) - len(
        wrong_reason | {"CBIN-S-537", "CBIN-S-549", "CBIN-S-550"})
    assert rule_faithful == 14 and "**14/24 (58%)**" in REPORT


# --- the mechanisms the report describes ---------------------------------------------

@pytest.mark.parametrize("fragment", [
    "CRLM No.67668 of 2022",                    # S-528
    "Dispute Case no. 27/2001",                 # S-533, S-537
    "W.P. (C) No. 2002/2002",                   # S-535
    "Writ Petition No.17133/2001",              # S-549
])
def test_h1_case_number_abbreviation_is_no_longer_a_negation(fragment):
    """H1 is fixed: the 'No.' of a case number is no longer read as 'no'. The
    tokenizer still yields 'no', but the negation rule leaves it out. The report's
    held-out numbers predate the fix; its correction notice says the re-run is
    pending the same inputs, and no new held-out number is claimed."""
    assert fragment in REPORT.replace("**", "")   # the report bolds the "No."
    assert "no" in tok(fragment) and "no" in NEGATIONS
    assert not _negated(fragment)


def test_report_carries_the_h1_correction_notice():
    notice = " ".join(_section("## Correction notice", "## 1. What was run").split())
    assert "Disclosed correction, not tuning" in notice
    assert "no new held-out number is claimed" in notice
    assert "pending" in notice and "all 24 held-out items cite SCR" in notice


def test_q_recorded_quotes_are_the_ones_the_report_says_are_missing_from_the_pdf():
    assert "liable even to the offence of contempt of Court" in ITEMS["CBIN-S-530"].row["evidence"]
    assert "shall not be the rule, but the exception" in ITEMS["CBIN-S-532"].row["evidence"]
    for item_id in ("CBIN-S-530", "CBIN-S-532"):
        assert A[item_id][3] == A[item_id][4], "Q items have the right grade"
        assert A[item_id][8].startswith("Q")
    # The committed RAG report records the same two items as quote mismatches.
    for item_id in ("CBIN-S-530", "CBIN-S-532"):
        assert re.search(rf"^\| {item_id} \| UNSUPPORTED \| UNSUPPORTED \| cited paragraph text "
                         r"differs from the recorded read \(chunking\)", RAG_REPORT, re.M)


# --- appendix B (whole benchmark, not held out) --------------------------------------

def test_appendix_b_lists_55_disagreements_with_gold_from_the_csv():
    # Columns: item, split, set, strength, gold, predicted, stage, group.
    assert len(APPENDIX_B) == 55
    assert len({r[0] for r in APPENDIX_B}) == 55
    for r in APPENDIX_B:
        it = ITEMS[r[0]]
        assert (r[1], r[3], r[4]) == (it.split.value, it.label_strength, it.label.value)
        assert r[4] != r[5]
        assert r[2] == ("HELD-OUT" if r[0] in HELD_IDS else
                        "DEV" if r[0] in {f"CBIN-S-{n}" for n in range(284, 299)} else "-")


def test_appendix_b_group_counts_match_the_section_3_3_table():
    counts = Counter(r[7] for r in APPENDIX_B)
    table = _section("### 3.3", "### 3.4")
    for group, n in counts.items():
        assert re.search(rf"^\| \*\*{group}\*\* \| [^|]+ \| {n} \|", table, re.M), group
    assert sum(counts.values()) == 55 and "| | **total** | **55** | | |" in table
    # Every held-out disagreement in appendix B is a label error in appendix A.
    held = {r[0] for r in APPENDIX_B if r[2] == "HELD-OUT"}
    assert held == {r[0] for r in APPENDIX_A if r[2] != r[5]}


def test_appendix_b_weak_items_split_e1_from_e2():
    for r in APPENDIX_B:
        if r[4] == "FAKE_INVENTED" and r[5] == "UNVERIFIABLE":
            assert r[7] == ("E1" if r[3] == "weak" else "E2")


def test_whole_benchmark_split_totals_are_consistent():
    """767 items minus the 55 listed disagreements = the 712 the report gives."""
    assert len(ITEMS) == 767
    by_split = Counter(it.split.value for it in ITEMS.values())
    wrong = Counter(r[1] for r in APPENDIX_B)
    for split, n in by_split.items():
        ok = n - wrong[split]
        assert re.search(rf"^\| {split} \| {n} \| {ok} \(\d+%\) \| ", REPORT, re.M), split
    assert "| **all** | **767** | **712 (93%)** |" in REPORT
    weak = [it for it in ITEMS.values() if it.label_strength == "weak"]
    weak_wrong = sum(ITEMS[r[0]].label_strength == "weak" for r in APPENDIX_B)
    assert len(weak) == 130 and f"| 130 | {130 - weak_wrong} (83%) |" in REPORT
