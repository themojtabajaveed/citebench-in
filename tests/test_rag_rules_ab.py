"""Rules A and B of judge_support: negation across sentences, and a number
bound to its predicate.

Built only from the non-held-out fixture judgments in tests/fixtures/judgments/
(unedited pdftotext output) and the batch 7 DEV items. The propositions here
are written for the test against those real paragraphs; no batch 13 or batch
14 text is used. Two known misfires of the rules are kept as strict xfails, so
that a later change that fixes them shows up.
"""
from pathlib import Path

import pytest

from citebench.dataset import load_all
from citebench.labeller import Support
from citebench.rag import (
    _clauses, _misbound_number, _negated_elsewhere, _sentences, chunk_paragraphs,
    content_tokens, judge_support, proposition_of,
)

JUDGMENTS = Path(__file__).parent / "fixtures" / "judgments"
RULE_A = "only the paragraph is negated, in the sentence that holds"
RULE_B = "sits in another number's clause"


def _chunks(path: str):
    return chunk_paragraphs((JUDGMENTS / f"{path}_EN.txt").read_text(encoding="utf-8"))


ADR = _chunks("2024_3_417_420")           # [2024] 3 S.C.R. 417
PKJ = _chunks("2024_12_543_558")          # [2024] 12 S.C.R. 543
NITYA = _chunks("2024_9_37_53")           # [2024] 9 S.C.R. 37


def para(chunks, n) -> str:
    return next(c.text for c in chunks if c.para == n)


# --- rule A: negation across sentences -------------------------------------------

# ADR para 4: sentence 1 states the ECI's request; sentence 2, "This request of
# the ECI has not been opposed by ... counsel for the petitioners".
ADR4_DROPPED_NOT = ("the ECI requested that the data filed before this Court be returned, "
                    "and the request was opposed by counsel for the petitioners")
ADR4_FAITHFUL = "the ECI requested that the data filed before this Court be returned to it"


def test_a_negation_in_another_sentence_does_not_support():
    j = judge_support(ADR4_DROPPED_NOT, para(ADR, 4))
    assert j.support is Support.DOES_NOT_SUPPORT and j.coverage == 1.0
    assert j.sentence.startswith("The request, therefore, of the ECI")   # best is sentence 1
    assert RULE_A in j.reason and "'counsel'" in j.reason


def test_a_faithful_proposition_from_one_sentence_still_supports():
    j = judge_support(ADR4_FAITHFUL, para(ADR, 4))
    assert j.support is Support.SUPPORTS


def test_a_only_looks_at_sentences_holding_a_word_the_best_sentence_lacks():
    sents = _sentences(para(ADR, 4))
    best = sents[0]
    # Every proposition word of the faithful reading is in sentence 1, so the
    # negated sentence 2 is never consulted.
    assert _negated_elsewhere(ADR4_FAITHFUL, content_tokens(ADR4_FAITHFUL), sents, best) is None
    assert _negated_elsewhere(ADR4_DROPPED_NOT, content_tokens(ADR4_DROPPED_NOT), sents, best) == "counsel"


def test_a_is_not_applied_to_a_negated_proposition():
    # A negated proposition whose negation the best sentence matches is left to
    # the other rules, even though an unnegated sentence holds one of its words.
    p = "SBI has not disclosed the alpha-numeric numbers of the electoral bonds purchased"
    sents = _sentences(para(ADR, 7))
    assert _negated_elsewhere(p, content_tokens(p), sents, sents[-1]) is None


@pytest.mark.xfail(strict=True, reason="known misfire: a negated sentence that affirms "
                   "('we have no doubt ... rightly convicted') is read as a negation")
def test_a_known_misfire_on_no_doubt():
    # NITYA para 33, sentence 1: "we have no doubt in our mind that the trial court
    # had rightly convicted the appellant"; sentence 2 answers the question.
    p = ("the question framed in paragraph 15 is answered in the affirmative, as the trial "
         "court rightly convicted the appellant")
    assert judge_support(p, para(NITYA, 33)).support is Support.SUPPORTS


# --- rule B: number bound to its predicate ----------------------------------------

# PKJ para 5, sentence 2: "He agreed to pay ₹50,000/(...) to the respondent, ...,
# and ₹15,000/(...) to the son, effective from July 2015."
PKJ5_SWAPPED = "the appellant agreed to pay 15,000 to the respondent"
PKJ5_FAITHFUL = "the appellant agreed to pay 50,000 to the respondent"


def test_clause_breaks():
    assert _clauses("A was accepted while B was rejected") == ["A was accepted ", " B was rejected"]
    assert _clauses("x; y whereas z") == ["x", " y ", " z"]
    assert _clauses("50 to the respondent, and 15 to the son") == ["50 to the respondent", " 15 to the son"]
    # Not a break: "and" without a comma, "while" inside a word, "andhra".
    for s in ("Sections 148 and 302", "meanwhile the appeal", "Mumbai, Andhra and Delhi"):
        assert _clauses(s) == [s]


def test_b_a_number_moved_to_another_clause_is_partial():
    j = judge_support(PKJ5_SWAPPED, para(PKJ, 5))
    assert j.support is Support.PARTIAL and j.coverage == 1.0
    assert RULE_B in j.reason and "clause of 15" in j.reason
    # The word named is the left neighbour, 'pay', which sits only in the first
    # clause (the shared-verb weakness below); 'respondent' is misplaced too.
    assert "'pay'" in j.reason


def test_b_a_number_in_its_own_clause_is_not_flagged():
    sents = _sentences(para(PKJ, 5))
    assert _misbound_number(PKJ5_FAITHFUL, sents) is None
    assert judge_support(PKJ5_FAITHFUL, para(PKJ, 5)).support is Support.SUPPORTS


def test_b_needs_the_number_in_the_paragraph_and_another_numbered_clause():
    sents = _sentences(para(PKJ, 5))
    # 99 is not in the paragraph: rule B has nothing to bind; the missing-number rule decides.
    assert _misbound_number("the appellant agreed to pay 99 to the respondent", sents) is None
    # One clause only: no other number's clause to sit in.
    assert _misbound_number("convicted 2 accused", ["The court convicted 2 accused."]) is None


@pytest.mark.xfail(strict=True, reason="known misfire: a verb shared by two numbers "
                   "('agreed to pay X to A, and Y to B') sits only in the first clause")
def test_b_known_misfire_on_a_shared_verb():
    assert judge_support("the appellant agreed to pay 15,000 to the son",
                         para(PKJ, 5)).support is Support.SUPPORTS


# --- DEV (batch 7) items on the fixture judgments --------------------------------

DEV_PAIRS = {          # same pairs as tests/test_rag.py
    "CBIN-S-284": (ADR, 7), "CBIN-S-285": (ADR, 5), "CBIN-S-286": (ADR, 3),
    "CBIN-S-288": (PKJ, 12), "CBIN-S-289": (PKJ, 20), "CBIN-S-293": (NITYA, 12),
}


def test_neither_rule_fires_on_the_dev_fixture_pairs():
    items = {it.item_id: it for it in load_all()}
    for item_id, (chunks, n) in DEV_PAIRS.items():
        assert 284 <= int(item_id.rsplit("-", 1)[1]) <= 298
        j = judge_support(proposition_of(items[item_id].text), para(chunks, n))
        assert RULE_A not in j.reason and RULE_B not in j.reason, (item_id, j.reason)
