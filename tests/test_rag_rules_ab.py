"""Rules A and B of judge_support: negation (affirming constructions, how far
a negation reaches, negation in another sentence, two-part propositions), and
a number bound to the wrong words.

Built only from the non-held-out fixture judgments in tests/fixtures/judgments/
(unedited pdftotext output) and the batch 7 DEV items. The propositions here
are written for the test against those real paragraphs; no batch 13 or batch
14 text is used. Known misfires are kept as strict xfails, so that a later
change that fixes them shows up.
"""
from pathlib import Path

import pytest

from citebench.dataset import load_all
from citebench.labeller import Support
from citebench.rag import (
    NEGATIONS, _mentions, _misbound_number, _negated_elsewhere, _negation_reach,
    _negation_tokens, _parts, _polarity_checks, _sentences, chunk_paragraphs,
    content_tokens, judge_support, proposition_of,
)

JUDGMENTS = Path(__file__).parent / "fixtures" / "judgments"
RULE_A = "only the paragraph is negated, in the sentence that holds"
RULE_B = "' goes with '"


def _chunks(path: str):
    return chunk_paragraphs((JUDGMENTS / f"{path}_EN.txt").read_text(encoding="utf-8"))


ADR = _chunks("2024_3_417_420")           # [2024] 3 S.C.R. 417
PKJ = _chunks("2024_12_543_558")          # [2024] 12 S.C.R. 543
NITYA = _chunks("2024_9_37_53")           # [2024] 9 S.C.R. 37
KUMAR = _chunks("2024_5_561_566")         # [2024] 5 S.C.R. 561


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


def test_a_no_doubt_affirms():
    # NITYA para 33, sentence 1: "we have no doubt in our mind that the trial court
    # had rightly convicted the appellant"; sentence 2 answers the question.
    # Before this pass this was a strict xfail (rule A read "no doubt" as a negation).
    p = ("the question framed in paragraph 15 is answered in the affirmative, as the trial "
         "court rightly convicted the appellant")
    sent1 = _sentences(para(NITYA, 33))[0]
    assert "no doubt" in sent1
    assert not [t for t in _negation_tokens(sent1) if t in NEGATIONS]
    assert judge_support(p, para(NITYA, 33)).support is Support.SUPPORTS


def test_a_not_only_is_not_a_negation_but_a_later_not_is():
    # KUMAR para 11, last sentence: "... was clearly distinguishable not only with respect
    # to their role in the case in hand but also, they were not involved in the murder ..."
    last = _sentences(para(KUMAR, 11))[-1]
    negs = [t for t in _negation_tokens(last) if t in NEGATIONS]
    assert "not only" in last and negs == ["not"]          # the second "not" is kept
    assert "involv" in _negation_reach(last) and "distinguishable" not in _negation_reach(last)


@pytest.mark.xfail(strict=True, reason="known limit: rule 2 reads polarity per sentence, so a "
                   "faithful proposition from the first half of a sentence whose second half "
                   "is negated is DOES_NOT_SUPPORT (scoping rule 2 breaks DEV S-288)")
def test_a_known_limit_sentence_level_polarity():
    p = ("the parity with Adesh Kumar and Pramod Kashyap was clearly distinguishable not only "
         "with respect to their role in the case in hand")
    assert judge_support(p, para(KUMAR, 11)).support is Support.SUPPORTS


def test_a_negation_reaches_forward_not_back():
    # KUMAR para 11, sentence 2: "Such facts have not been placed before the High Court."
    s = _sentences(para(KUMAR, 11))[1]
    assert s.startswith("Such facts have not been placed")
    assert "fact" not in _negation_reach(s) and "plac" in _negation_reach(s)
    # ADR para 4, sentence 2: the names after "not been opposed by" do not use up the reach.
    assert "counsel" in _negation_reach(_sentences(para(ADR, 4))[1])


def test_a_looks_only_at_the_sentence_the_rest_of_the_proposition_comes_from():
    # A faithful proposition from KUMAR para 11 sentences 1 and 3. Sentence 1 is the
    # best match; the words it lacks ("relevant", "ought", "placed") come from sentence 3,
    # which is not negated. Sentence 2, "Such facts have not been placed before the High
    # Court", also holds "placed" inside a negation's reach, but it is not the source.
    # Before this pass rule A fired on sentence 2.
    p = ("the fact relating to the murder of Ajay Kumar Police Constable was a relevant fact "
         "which ought to have been placed before the High Court")
    sents = _sentences(para(KUMAR, 11))
    j = judge_support(p, para(KUMAR, 11))
    assert j.sentence == sents[0]
    assert "plac" in _negation_reach(sents[1]) and "plac" in content_tokens(p)
    assert _negated_elsewhere(p, content_tokens(p), sents, sents[0]) is None
    assert j.support is Support.SUPPORTS


# --- rule A: two-part propositions -------------------------------------------------

# PKJ para 5, sentence 3: "the appellant contended that ... the Family Court had become
# functus officio ..."; sentence 4: "the provisions of Section 26 of the HMA do not
# permit granting of maintenance to an adult male child".
PKJ5_TWO_PART = ("the appellant contended that the Family Court had become functus officio "
                 "following the dismissal of his divorce petition, and that the provisions of "
                 "Section 26 of the HMA do not permit granting of maintenance to an adult male child")


def test_two_part_proposition_is_checked_part_by_part():
    assert len(_parts(PKJ5_TWO_PART)) == 2
    sents = _sentences(para(PKJ, 5))
    checks = _polarity_checks(PKJ5_TWO_PART, sents[2], sents)
    assert [s for _, s, _ in checks] == [sents[2], sents[3]]
    j = judge_support(PKJ5_TWO_PART, para(PKJ, 5))
    # Before this pass: DOES_NOT_SUPPORT, the whole (negated) proposition against the
    # unnegated sentence 3. Now no negation rule fires; "Sections 24 and 26" decides.
    assert j.support is not Support.DOES_NOT_SUPPORT and "negated" not in j.reason


def test_two_part_proposition_with_one_part_flipped_does_not_support():
    p = PKJ5_TWO_PART.replace("do not permit", "permit")
    j = judge_support(p, para(PKJ, 5))
    assert j.support is Support.DOES_NOT_SUPPORT
    assert "for part 2 of 2 of the proposition" in j.reason


def test_parts_from_one_sentence_are_compared_together():
    # Both parts go with sentence 4, so the whole proposition is compared with it.
    p = ("the provisions of Section 26 of the HMA do not permit maintenance, but the "
         "adult male child is not covered by Section 26")
    sents = _sentences(para(PKJ, 5))
    assert len(_parts(p)) == 2
    assert _polarity_checks(p, sents[3], sents) == [(p, sents[3], "")]


def test_short_parts_are_not_split():
    assert _parts("the appeal is dismissed; no costs") == ["the appeal is dismissed; no costs"]


# --- rule B: a number bound to the wrong words -------------------------------------

# PKJ para 5, sentence 2: "He agreed to pay ₹50,000/(Rupees fifty thousand only) to the
# respondent, ..., and ₹15,000/(Rupees fifteen thousand only) to the son, effective from
# July 2015."
PKJ5_SWAPPED = "the appellant agreed to pay 15,000 to the respondent"
PKJ5_FAITHFUL = "the appellant agreed to pay 50,000 to the respondent"
# PKJ para 9, two sentences: "i. ₹1,15,000/- (Rupees one lakh fifteen thousand only) per
# month as pendente lite maintenance to the wife and the son ..." and "ii. ₹35,000/-
# (Rupees thirty five thousand only) per month to the son from 15.07.2016, until he
# attains the age of 26 years ... This amount shall be subject to a 10% increase every
# two years ..."
PKJ9_SWAPPED = "the Family Court granted Rs. 35,000 per month as pendente lite maintenance to the wife and the son"
PKJ9_FAITHFUL = "the Family Court granted Rs. 1,15,000 per month as pendente lite maintenance to the wife and the son"


def test_mentions_read_amounts_written_numbers_and_dates():
    m, = _mentions("i. ₹1,15,000/- (Rupees one lakh fifteen thousand only) per month as pendente "
                   "lite maintenance")
    assert (m.value, m.unit) == ("115000", "rs")              # digits and words: one mention
    assert m.right[:2] == ("month", "pendente")
    m, = _mentions("shall be paid within a period of eight (8) weeks from today.")
    assert (m.value, m.unit, m.left) == ("8", "week", ("period", "paid"))
    ms = _mentions("vide the judgment and order dated 20.01.1997 passed in Sessions Trial No. 17 "
                   "of 1993 convicted the appellant")
    assert [(x.value, x.unit) for x in ms] == [("1997-01-20", "date"), ("17", "§no"), ("1993", "yyyy")]
    m = _mentions("until he attains the age of 26 years or becomes financially independent")[0]
    assert (m.value, m.unit, m.left) == ("26", "year", ("age", "attain", "until"))
    assert [(x.value, x.unit) for x in _mentions("a 10% increase every two years")] == [
        ("10", "percent"), ("2", "year")]


def test_b_amount_moved_to_another_sentence_is_partial():
    j = judge_support(PKJ9_SWAPPED, para(PKJ, 9))
    assert j.support is Support.PARTIAL
    assert "'pendente' goes with 'rs 1,15,000 rupees one lakh fifteen thousand'" in j.reason
    assert judge_support(PKJ9_FAITHFUL, para(PKJ, 9)).support is Support.SUPPORTS
    p = PKJ9_FAITHFUL.replace("Rs. 1,15,000", "Rupees one lakh fifteen thousand")
    assert judge_support(p, para(PKJ, 9)).support is Support.SUPPORTS


def test_b_written_number_bound_to_the_wrong_words_is_partial():
    p = "maintenance to the son runs until he attains the age of two years or becomes financially independent"
    j = judge_support(p, para(PKJ, 9))
    assert j.support is Support.PARTIAL
    assert "'age' goes with '26 years', not with 'two years'" in j.reason
    assert judge_support(p.replace("two years", "26 years"), para(PKJ, 9)).support is Support.SUPPORTS


def test_b_written_and_digit_numbers_are_the_same_number():
    # PKJ para 16: "shall be paid within a period of eight (8) weeks from today"
    p = "the arrears of maintenance to the wife and the son shall be paid within a period of eight weeks"
    assert _misbound_number(p, _sentences(para(PKJ, 16))) is None


def test_b_a_number_moved_to_another_clause_is_partial():
    j = judge_support(PKJ5_SWAPPED, para(PKJ, 5))
    assert j.support is Support.PARTIAL and j.coverage == 1.0
    assert "'pay' goes with 'rs 50,000 rupees fifty thousand', not with '15,000'" in j.reason


def test_b_a_number_in_its_own_clause_is_not_flagged():
    sents = _sentences(para(PKJ, 5))
    assert _misbound_number(PKJ5_FAITHFUL, sents) is None
    assert judge_support(PKJ5_FAITHFUL, para(PKJ, 5)).support is Support.SUPPORTS


def test_b_a_verb_shared_by_two_numbers_is_not_flagged():
    # Before this pass rule B misfired here ("pay" sits only in the first clause): a
    # strict xfail. The right anchor "son" is now found next to the paragraph's 15,000.
    assert _misbound_number("the appellant agreed to pay 15,000 to the son",
                            _sentences(para(PKJ, 5))) is None


@pytest.mark.xfail(strict=True, reason="known misfire of the dropped-conjunct rule: "
                   "'28.02.2009, and ₹15,000' reads as the conjunction '2009 and 15'")
def test_known_misfire_shared_verb_judged_partial_by_the_year_rule():
    assert judge_support("the appellant agreed to pay 15,000 to the son",
                         para(PKJ, 5)).support is Support.SUPPORTS


def test_b_needs_the_number_in_the_paragraph_and_another_of_the_same_unit():
    sents = _sentences(para(PKJ, 5))
    # 99 is not in the paragraph and has no unit: rule B has nothing to bind; the
    # missing-number rule decides.
    assert _misbound_number("the appellant agreed to pay 99 to the respondent", sents) is None
    # One mention only: no other number to sit with.
    assert _misbound_number("convicted 2 accused", ["The court convicted 2 accused."]) is None


def test_b_leaves_section_numbers_and_years_alone():
    # NITYA para 2: Sections 148 / 147, and the trial year, are identifiers, not quantities.
    p = ("the Sessions Judge convicted another accused Shree Dev under Section 148 IPC "
         "in Sessions Trial No. 17 of 1997")
    assert _misbound_number(p, _sentences(para(NITYA, 2))) is None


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
