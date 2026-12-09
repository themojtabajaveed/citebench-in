"""RAG tests: paragraph chunking, chunk ranking and the grounded verdict (no network).

The fixture texts in tests/fixtures/judgments/ are unedited pdftotext output
of four real judgment PDFs from the public S3 mirror (file name = the SC
metadata ``path`` + ``_EN``); every proposition comes from a benchmark item.
"""
from pathlib import Path

import pytest

from citebench.dataset import load_all
from citebench.labeller import Label, Support
from citebench.rag import (
    Chunk, _negated, _numbering, _sentences, chunk_paragraphs, ground, judge_support,
    judgment_pdf_url, proposition_of, rank_chunks,
)
from citebench.resolver import IndexRecord, MetadataIndex, Resolver, tok

FIX = Path(__file__).parent / "fixtures"
SC = MetadataIndex.from_jsonl(FIX / "sc_index.jsonl")
RESOLVER = Resolver(SC, MetadataIndex.from_jsonl(FIX / "hc_index.jsonl"))
ITEMS = {it.item_id: it for it in load_all()}


def judgment(path: str) -> str:
    return (FIX / "judgments" / f"{path}_EN.txt").read_text(encoding="utf-8")


ADR = chunk_paragraphs(judgment("2024_3_417_420"))            # [2024] 3 S.C.R. 417
PKJ = chunk_paragraphs(judgment("2024_12_543_558"))           # [2024] 12 S.C.R. 543
NITYA = chunk_paragraphs(judgment("2024_9_37_53"))            # [2024] 9 S.C.R. 37
NO_ONE = chunk_paragraphs(judgment("2024_5_561_566"))         # [2024] 5 S.C.R. 561


def para(chunks, n) -> str:
    return next(c.text for c in chunks if c.para == n)


def prop(item_id) -> str:
    return proposition_of(ITEMS[item_id].text)


def contains(haystack: str, needle: str) -> bool:
    return f" {' '.join(tok(needle))} " in f" {' '.join(tok(haystack))} "


# --- chunking ----------------------------------------------------------------------

@pytest.mark.parametrize("chunks,n", [(ADR, 10), (PKJ, 43), (NITYA, 34), (NO_ONE, 14)])
def test_paragraphs_are_numbered_one_to_n(chunks, n):
    assert [c.para for c in chunks] == list(range(1, n + 1))
    assert all(c.text for c in chunks)


def test_headnote_is_skipped_and_judgment_tail_cut():
    # Para 1 is the judgment's, not the headnote's "Issue for Consideration".
    assert PKJ[0].text == "Leave granted."
    assert ADR[0].text.startswith("An application has been filed by the Election Commission")
    assert PKJ[-1].text.endswith("The Registry to draw a decree accordingly.")
    assert "Result of the case" not in PKJ[-1].text and "Headnotes prepared" not in PKJ[-1].text


def test_page_furniture_and_footnotes_are_dropped():
    # Para 2 runs across a page break with a footnote ("1 HMA") and the running
    # heads "546", "[2024] 12 S.C.R.", "Digital Supreme Court Reports".
    p2 = para(PKJ, 2)
    assert contains(p2, "along with all pending applications, with costs of "
                        "Rs. 1,00,000/- (Rupees one lakh only). By the same common order")
    for furniture in ("Digital Supreme Court Reports", "[2024] 12 S.C.R.", "546", "HMA Rs."):
        assert furniture not in p2
    # Odd pages carry the case title as running head: never inside a paragraph.
    assert not any("Parvin Kumar Jain v. Anju Jain" in c.text for c in PKJ)


def test_quoted_numbered_lists_stay_inside_their_paragraph():
    # Para 19 quotes a post-mortem list "1. Incised wound ... 7. ..."; para 30 quotes
    # paras 21, 20 and 22 of another judgment. Neither breaks the numbering.
    assert "1. Incised wound" in para(NITYA, 19) and "7. Multiple incise wound" in para(NITYA, 19)
    assert "21. The factum of causing" in para(NITYA, 30)
    assert para(NITYA, 20).startswith("At the relevant point of time")


def test_lost_paragraph_one_is_recovered():
    # pdftotext gives no "1." here: the judgment opens "Leave granted." then "2.".
    assert NO_ONE[0].text.endswith("Leave granted.")
    assert NO_ONE[1].text.startswith("These appeals arise from a Common Order")


def test_numbering_chain_on_a_real_sequence():
    # The "N." lines of 2024_12_1743_1794 ([2024] 12 S.C.R. 1743), in text order.
    # No "1." survives extraction; statute sections 6, 7, 8, 14 are quoted in
    # para 5; "6. That is why" is a wrapped "Section 6." mid-sentence; sections
    # 16-18 of another Act and two "1. 2. 3." lists are quoted later. The
    # judgment's own run is 2-9, with the bare "6." (index 9) after the wrap.
    seq = [2, 3, 4, 5, 6, 7, 8, 14, 6, 6, 16, 17, 18, 7, 8, 1, 2, 3, 1, 2, 3, 9]
    chain = _numbering(seq)
    assert chain == [0, 1, 2, 3, 9, 13, 14, 21]
    assert [seq[i] for i in chain] == list(range(2, 10))


def test_numbering_edge_cases():
    assert _numbering([]) == []
    assert _numbering([40, 41]) == []          # a run must start at most at MAX_GAP
    assert _numbering([1, 2, 6]) == [0, 1]     # a jump past MAX_GAP ends the run
    assert _numbering([1, 3, 4]) == [0, 1, 2]  # one lost number is tolerated


def test_text_without_judgment_paragraphs_gives_no_chunks():
    # The headnote part of a real judgment: numbered "[Paras ...]" refs, no "N." lines.
    head = judgment("2024_3_417_420").split("Judgment / Order of the Supreme Court")[0]
    assert chunk_paragraphs(head) == []
    assert chunk_paragraphs("") == []


# --- ranking -----------------------------------------------------------------------

def test_cited_paragraph_ranks_first_for_a_supported_proposition():
    ranked = rank_chunks(PKJ, prop("CBIN-S-287"))
    assert ranked[0][0].para == 10
    scores = [s for _, s in ranked]
    assert scores == sorted(scores, reverse=True) and all(s > 0 for s in scores)


def test_ranking_is_the_resolver_bm25_over_paragraphs():
    q = prop("CBIN-S-284")
    idx = MetadataIndex.from_records(IndexRecord(title=c.text) for c in ADR)
    want = dict(idx.scores(q))
    assert {c.para: s for c, s in rank_chunks(ADR, q)} == {i + 1: s for i, s in want.items()}


def test_paragraphs_sharing_no_word_are_not_ranked():
    assert rank_chunks(ADR, "zzzz") == []
    assert len(rank_chunks(PKJ, prop("CBIN-S-287"))) < len(PKJ)


# --- support -----------------------------------------------------------------------

def test_supports_when_the_paragraph_states_the_proposition():
    j = judge_support(prop("CBIN-S-284"), para(ADR, 7))
    assert j.support is Support.SUPPORTS and j.coverage >= 0.8


def test_negated_paragraph_does_not_support():
    # ECI "did not retain a copy" vs "the ECI retained a copy".
    j = judge_support(prop("CBIN-S-286"), para(ADR, 3))
    assert j.support is Support.DOES_NOT_SUPPORT
    assert "did not retain" in j.sentence and "only the paragraph is negated" in j.reason


def test_paragraph_about_something_else_does_not_support():
    j = judge_support(prop("CBIN-S-289"), para(PKJ, 20))
    assert j.support is Support.DOES_NOT_SUPPORT and j.coverage < 0.5
    assert "settlement" in j.missing


def test_missing_number_makes_it_partial():
    # S-293's convictions under "Sections 147 and 302/149" against Nitya Nand
    # para 12, which does not mention section 147.
    j = judge_support(prop("CBIN-S-293"), para(NITYA, 12))
    assert j.support is Support.PARTIAL and "147" in j.reason


def test_scope_restricted_makes_partial():
    j = judge_support(
        "the only requirement for initiation of action is prior issuance of a warrant",
        "the sine qua non for initiation of an action is prior issuance of warrant of arrest",
    )
    assert j.support is Support.PARTIAL
    assert "only" in j.reason and "scope" in j.reason


def test_absolute_vs_conditional_makes_partial():
    j = judge_support(
        "the court has never allowed such relief in any circumstances",
        "the court has not allowed such relief, however, if certain conditions are met, exceptions apply",
    )
    assert j.support is Support.PARTIAL
    assert "never" in j.reason and "however" in j.reason


def test_dropped_conjunct_makes_partial():
    j = judge_support(
        "convicted under Section 302 of IPC",
        "convicted under Sections 148 and 302 of IPC",
    )
    assert j.support is Support.PARTIAL
    assert "148" in j.reason


def test_known_over_read_words_present_meaning_wrong():
    # Gold PARTIAL: para 5 lists directions (i) through (vi); the proposition
    # drops direction (iv). The dropped_conjunct rule catches the missing 'iv'.
    j = judge_support(prop("CBIN-S-285"), para(ADR, 5))
    assert j.support is Support.PARTIAL
    assert "iv" in j.reason


def test_sentence_split_respects_legal_abbreviations():
    s = _sentences(para(PKJ, 12))
    assert s[0].startswith("The High Court also dismissed")
    assert "Ors. v. H.N, Rai and Ors.,2 observing" in s[0] and "not applicable" in s[0]
    j = judge_support(prop("CBIN-S-288"), para(PKJ, 12))
    assert j.sentence == s[0] and j.support is Support.DOES_NOT_SUPPORT


# --- case-number "No." is not a negation ---------------------------------------------
# Every string below is cut from the fixture judgments in tests/fixtures/judgments/
# (checked by test_case_number_and_negation_strings_are_real); none comes from
# the held-out batch.

FIXTURE_TEXT = " ".join(judgment(p) for p in
                        ("2024_3_417_420", "2024_12_543_558", "2024_9_37_53", "2024_5_561_566"))

CASE_NUMBER_SENTENCES = [
    "It was thereafter that Criminal Appeal No. 1348 of 2014 came to be registered.",
    "Consequently, an FIR being Case Crime No.60 of 2013 was registered under Section 302 IPC.",
    "The appellant then preferred petition for special leave to appeal before this Court "
    "being SLP(Criminal) No. 750/2013.",
    "On the basis of the FIR, Crime No. 237/1992 was registered at P.S.",
    "Learned counsel for respondent No. 1 submits that the appellant was very much a part "
    "of the unlawful assembly",
    "(Miscellaneous Application Diary No 11805 of 2024)",
]

NEGATION_SENTENCES = [
    "There is no reason to interfere with the same.",
    "Thus, we see no merit in the appeal which is accordingly dismissed.",
    "No fire was shot for causing injury either to PW-1 or to the deceased.",
    "no overt act is required to be imputed to a particular person when the charge is "
    "under Section 149",
    "People did not find any cartridge or empty cartridge",
]


def test_case_number_and_negation_strings_are_real():
    for s in CASE_NUMBER_SENTENCES + NEGATION_SENTENCES:
        assert contains(FIXTURE_TEXT, s), s


@pytest.mark.parametrize("sentence", CASE_NUMBER_SENTENCES)
def test_case_number_no_is_not_a_negation(sentence):
    assert "no" in tok(sentence)          # the tokenizer still sees "no"...
    assert not _negated(sentence)         # ...but the negation rule does not


@pytest.mark.parametrize("sentence", NEGATION_SENTENCES)
def test_real_negations_still_count(sentence):
    assert _negated(sentence)


@pytest.mark.parametrize("sentence", [
    s.replace("There is", "In Criminal Appeal No. 1348 of 2014 there is")
    if s.startswith("There is") else "In Criminal Appeal No. 1348 of 2014, " + s
    for s in NEGATION_SENTENCES
])
def test_negation_next_to_a_case_number_still_counts(sentence):
    assert _negated(sentence)


@pytest.mark.parametrize("text", [
    "No. The appeal fails.",                 # "No." answering, then a sentence
    "the answer is no.",                     # "no." at the end
    "No 2 witnesses supported the prosecution.",   # sentence-initial, undotted
    "there were no 2 versions of the event",       # lowercase, undotted
    "No. of witnesses examined",             # "No." not followed by a digit
])
def test_ambiguous_no_stays_a_negation(text):
    # Constructed boundary cases: when it is not clearly a case number the
    # rule keeps "no" as a negation (a missed negation would be a false SUPPORTS).
    assert _negated(text)


def test_case_number_in_paragraph_does_not_flip_support():
    # Before the fix the "No." made only the paragraph negated: DOES_NOT_SUPPORT.
    j = judge_support("an FIR was registered under Section 302 IPC",
                      CASE_NUMBER_SENTENCES[1])
    assert j.support is Support.SUPPORTS, j.reason
    j = judge_support("the criminal appeal came to be registered",
                      CASE_NUMBER_SENTENCES[0])
    assert j.support is Support.SUPPORTS, j.reason


def test_case_number_in_proposition_does_not_flip_support():
    j = judge_support("Criminal Appeal No. 1348 of 2014 came to be registered",
                      "It was thereafter that the criminal appeal 1348 of 2014 came to be registered.")
    assert j.support is Support.SUPPORTS, j.reason


def test_real_negation_beside_a_case_number_still_does_not_support():
    j = judge_support("the court found merit in the appeal in Criminal Appeal No. 1348 of 2014",
                      "In Criminal Appeal No. 1348 of 2014 we see no merit in the appeal.")
    assert j.support is Support.DOES_NOT_SUPPORT
    assert "only the paragraph is negated" in j.reason


def test_case_number_no_is_not_an_absolute():
    # A proposition with a real "not" and a case-number "No." against a
    # conditional paragraph: "no" must not count as the absolute "no".
    j = judge_support(
        "the court has not allowed such relief in Criminal Appeal No. 1348 of 2014",
        "In Criminal Appeal No. 1348 of 2014 the court has not allowed such relief, "
        "if certain conditions are met")
    assert "absolute" not in j.reason
    # A real absolute "no" is still caught.
    j = judge_support("no relief is allowed in such cases",
                      "No relief is allowed in such cases unless the conditions are met.")
    assert j.support is Support.PARTIAL and "'no' vs 'unless'" in j.reason


def test_proposition_of():
    assert prop("CBIN-S-287").startswith("the High Court considered whether the Family Court")
    assert proposition_of(ITEMS["CBIN-S-231"].text) is None
    assert proposition_of("") is None


# --- grounded verdict --------------------------------------------------------------

def verdict(item_id, chunks, **kw):
    return ground(RESOLVER.resolve(ITEMS[item_id].parse()), chunks, **kw)


def test_unsupported_verdict_quotes_the_cited_paragraph():
    v = verdict("CBIN-S-286", ADR)
    assert v.decision.label is Label.UNSUPPORTED and v.decision.support is Support.DOES_NOT_SUPPORT
    assert v.cited == Chunk(3, para(ADR, 3)) and v.quotes[0] == v.cited
    text = v.render()
    assert text.startswith("Verdict: UNSUPPORTED (DOES_NOT_SUPPORT):")
    assert f'¶3 (cited): "{para(ADR, 3)}"' in text
    assert "Retrieved case: ASSOCIATION FOR DEMOCRATIC REFORMS" in text
    assert "([2024] 3 S.C.R. 417; 2024 INSC 209)" in text
    assert "Supported by ¶3: no (DOES_NOT_SUPPORT;" in text
    assert "Judgment text: 10 numbered paragraphs." in text


def test_supported_verdict_quotes_one_paragraph():
    v = verdict("CBIN-S-287", PKJ)
    assert v.decision.label is Label.REAL_OK
    assert [c.para for c in v.quotes] == [10]          # best BM25 match is the cited para
    assert "Supported by ¶10: yes (SUPPORTS;" in v.render()


def test_verdict_also_quotes_the_best_match_when_it_differs():
    v = verdict("CBIN-S-289", PKJ)
    assert [c.para for c in v.quotes] == [20, v.best[0].para] and v.best[0].para != 20
    assert "(best match for the proposition)" in v.render()


def test_wrong_paragraph_verdict():
    v = verdict("CBIN-S-231", PKJ)                     # para 53 of a 43-para judgment
    assert v.decision.label is Label.REAL_WRONG_PARA and v.quotes == ()
    assert "Cited para 53: not in the judgment." in v.render()


def test_cited_para_override_for_items_that_keep_it_outside_the_text():
    # Synthetic v0.1 items carry the cited para in the mutation note, not the text.
    result = RESOLVER.resolve_text("Parvin Kumar Jain v. Anju Jain, [2024] 12 S.C.R. 543")
    assert ground(result, PKJ).decision.label is Label.REAL_OK
    assert ground(result, PKJ, cited_para=76).decision.label is Label.REAL_WRONG_PARA


def test_no_text_means_unverifiable():
    v = verdict("CBIN-S-286", None)
    assert v.decision.label is Label.UNVERIFIABLE and v.decision.reason == "para 3 cited but not checked"
    assert "Judgment text: not available" in v.render() and "Supported: not judged" in v.render()


def test_unresolved_case():
    result = RESOLVER.resolve_text("Deviprasad v. Devgiri Alloys Pvt. Ltd., (2022) 8 SCC 616, para 4")
    v = ground(result, None)
    assert v.record is None and v.decision.label is Label.FAKE_INVENTED
    assert "Retrieved case: none" in v.render()


def test_judgment_pdf_url():
    rec = SC.record(SC.by_key(ITEMS["CBIN-S-231"].parse().key)[0])
    assert judgment_pdf_url(rec) == ("https://indian-supreme-court-judgments.s3.amazonaws.com"
                                     "/data/pdf/year=2024/english/2024_12_543_558_EN.pdf")
    assert judgment_pdf_url(IndexRecord(title="X", path="2024_3_417_420_EN.pdf")).endswith(
        "/year=2024/english/2024_3_417_420_EN.pdf")
    assert judgment_pdf_url(IndexRecord(title="X")) is None
