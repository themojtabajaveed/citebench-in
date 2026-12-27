"""Write the conformance file that pins the demo's JavaScript entailment rules
(demo/entailment.js) to the Python judge (citebench.rag.judge_support).

    python -m scripts.gen_entailment_conformance

Each case is a (proposition, paragraph) pair and the Python judge's output
for it: support grade, coverage, missing words, best-matching sentence,
reason, plus the rule that decided and the demo verdict it maps to.
tests/js/entailment_conformance.js runs the JavaScript port over the same
inputs and must reproduce every field. tests/test_demo_conformance.py checks
that the committed file is what this script writes now, so a change to the
Python rules fails the tests until the file is regenerated (and the port
updated to match).

Cases:

- every T4 item with a recorded paragraph quote (batches 7 and 13): the
  proposition against the paragraph text recorded by the manual read;
- the proposition/paragraph pairs that tests/test_rag.py judges, with the
  paragraph cut from the fixture judgments in tests/fixtures/judgments/;
- the propositions of tests/test_rag_rules_ab.py (rules A and B) against
  their fixture judgment paragraphs;
- the literal strings of tests/test_rag.py's rule tests;
- the demo's bundled synthetic examples (demo/examples.js);
- constructed edge cases: every coverage k/n for n <= 20 (percent rounding
  and both thresholds), whitespace that Python and JavaScript disagree on,
  abbreviations, astral characters, empty inputs, and the case-number "No."
  that is not a negation (with the ambiguous forms that still are).

No network.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from citebench.dataset import load_all
from citebench.labeller import Support
from citebench.rag import SupportJudgment, chunk_paragraphs, judge_support, proposition_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "fixtures" / "entailment_conformance.json"
EXAMPLES_JS = ROOT / "demo" / "examples.js"
JUDGMENTS = ROOT / "tests" / "fixtures" / "judgments"

_QUOTE = re.compile(r'^Para (\d+) text \(official S3 PDF\): "(.*?)"\. Support grade:', re.S)
_EXAMPLES = re.compile(r"/\* BEGIN EXAMPLES \*/(.*?)/\* END EXAMPLES \*/", re.S)

# Pairs judged in tests/test_rag.py: item -> (fixture judgment path, paragraph).
TEST_RAG_PAIRS = {
    "CBIN-S-284": ("2024_3_417_420", 7),
    "CBIN-S-285": ("2024_3_417_420", 5),
    "CBIN-S-286": ("2024_3_417_420", 3),
    "CBIN-S-288": ("2024_12_543_558", 12),
    "CBIN-S-289": ("2024_12_543_558", 20),
    "CBIN-S-293": ("2024_9_37_53", 12),
}

# Pairs judged in tests/test_rag_rules_ab.py (rules A and B): a proposition
# written for the test, against a fixture judgment paragraph.
RULE_AB_PAIRS = [
    ("rule-a-dropped-not", "the ECI requested that the data filed before this Court be returned, "
     "and the request was opposed by counsel for the petitioners", "2024_3_417_420", 4),
    ("rule-a-faithful", "the ECI requested that the data filed before this Court be returned to it",
     "2024_3_417_420", 4),
    ("rule-a-negated-proposition", "SBI has not disclosed the alpha-numeric numbers of the "
     "electoral bonds purchased", "2024_3_417_420", 7),
    ("rule-a-no-doubt", "the question framed in paragraph 15 is answered in the affirmative, as the "
     "trial court rightly convicted the appellant", "2024_9_37_53", 33),
    ("rule-b-swapped", "the appellant agreed to pay 15,000 to the respondent", "2024_12_543_558", 5),
    ("rule-b-faithful", "the appellant agreed to pay 50,000 to the respondent", "2024_12_543_558", 5),
    ("rule-b-shared-verb", "the appellant agreed to pay 15,000 to the son", "2024_12_543_558", 5),
    ("rule-b-number-absent", "the appellant agreed to pay 99 to the respondent", "2024_12_543_558", 5),
]

# Literal strings from tests/test_rag.py's rule tests.
TEST_RAG_LITERALS = [
    ("the only requirement for initiation of action is prior issuance of a warrant",
     "the sine qua non for initiation of an action is prior issuance of warrant of arrest"),
    ("the court has never allowed such relief in any circumstances",
     "the court has not allowed such relief, however, if certain conditions are met, exceptions apply"),
    ("convicted under Section 302 of IPC",
     "convicted under Sections 148 and 302 of IPC"),
]

# Hand-written inputs aimed at the places where a naive port would diverge.
EDGE_CASES = [
    ("empty proposition", "", "The appeal is dismissed."),
    ("empty paragraph", "the appeal is dismissed", ""),
    ("whitespace-only paragraph", "the appeal is dismissed", "  　 "),
    ("stopwords only", "it is what it is", "It is what it is."),
    ("negated proposition only", "the appeal was not dismissed", "The appeal was dismissed."),
    ("negated paragraph only", "the appeal was dismissed", "The appeal was not dismissed."),
    ("both negated, no conditional", "no appeal lies against the order",
     "No appeal lies against the order."),
    ("absolute without negation", "the court always grants bail in such cases",
     "The court grants bail in such cases if the accused cooperates."),
    ("missing number", "interest at 9 percent was awarded on the decree",
     "Interest at 6 percent was awarded on the decree."),
    ("dropped conjunct, letters", "the directions (i) and (iii) were issued",
     "The directions (i) and (iii) were issued and 4 and 5 were withdrawn."),
    ("conjunct both present", "Sections 148 and 302 apply", "Sections 148 and 302 apply."),
    ("abbreviations do not end a sentence",
     "the decision in Ors. v. H.N. Rai was followed",
     "Reliance was placed on Ram Lal and Ors. v. H.N. Rai and Ors. The decision was followed. "
     "No. 3 of the list, Mr. Shah and Smt. Devi, all agree."),
    ("single-letter initial", "A. K. Gopalan was cited", "The case of A. K. Gopalan was cited. It was relevant."),
    ("break before quote and bracket", "the clause says nothing about rent",
     "The clause was read. “It says nothing about rent.” (It was then set aside.) 'Agreed.'"),
    ("break after ; ? !", "costs were awarded",
     "Were costs awarded? Yes; Costs were awarded! Nothing further."),
    ("Python-only whitespace \\x1c..\\x1f, \\x85",
     "the writ was allowed",
     "The writ was heard.\x1cThe writ was allowed.\x85The matter closed.\x1f"),
    ("JavaScript-only whitespace \\ufeff",
     "the writ was allowed",
     "﻿The writ was heard.﻿The writ was allowed.﻿"),
    ("unicode spaces at a break", "the petition was disposed of",
     "Notice was issued. The petition was disposed of. Ordered."),
    ("dotted capital I and Kelvin sign", "İndia and the Kerala bench",
     "India and the Kerala bench agreed."),
    ("astral characters decide the tie-break",
     "the order was upheld",
     "The order was upheld \U0001F600\U0001F600\U0001F600. The order was upheld here."),
    ("tie keeps the first sentence", "the order was upheld",
     "The order was upheld. The order was upheld."),
    ("stemming", "the courts considered the pending applications",
     "The court considers pending application."),
    ("case-number No. is not a negation", "the criminal appeal came to be registered",
     "It was thereafter that Criminal Appeal No. 1348 of 2014 came to be registered."),
    ("case-number No. without a space", "the petition was registered",
     "Writ Petition No.4417 of 2019 was registered."),
    ("undotted No after a word", "the application was listed",
     "Miscellaneous Application Diary No 11805 of 2024 was listed."),
    ("No(s). and an absolute no", "no relief is allowed in SLP No(s). 880",
     "No relief is allowed in SLP No(s). 880 unless the conditions are met."),
    ("case number beside a real negation", "the respondent No. 1 appeared",
     "Respondent No. 1 did not appear."),
    ("sentence-initial No 2 stays a negation", "two witnesses supported the prosecution",
     "No 2 witnesses supported the prosecution."),
    ("No. then a sentence stays a negation", "the appeal fails", "No. The appeal fails."),
    ("Python-only whitespace after No.", "the petition was registered",
     "Writ Petition No.\x1c55 was registered."),
    ("non-ASCII letter before No.", "the petition was registered",
     "The petition\u00e9No.55 was registered."),
    ("non-ASCII digit after No. stays a negation", "the petition was registered",
     "Writ Petition No.\u0663 was registered."),
    ("rule A: negated later sentence", "the appeal was dismissed with costs",
     "The appeal was dismissed. There shall be no order as to costs."),
    ("rule A: negated later sentence, word also in the best one", "the appeal was dismissed",
     "The appeal was dismissed. No costs."),
    ("rule A: duplicate best sentence", "the appeal was dismissed with costs",
     "The appeal was dismissed. The appeal was dismissed. Costs were not awarded."),
    ("rule B: while", "the claim of 7 workmen was accepted",
     "The claim of 9 workmen was accepted, while the claim of 7 others was rejected."),
    ("rule B: whereas, upper case", "the claim of 7 workmen was accepted",
     "The claim of 9 workmen was accepted WHEREAS the claim of 7 others was rejected."),
    ("rule B: semicolon", "interest at 9 percent on the principal",
     "Interest at 6 percent on the principal; 9 percent on the costs."),
    ("rule B: comma and", "interest at 9 percent on the principal",
     "Interest at 6 percent on the principal, and 9 percent on the costs."),
    ("rule B: Python-only whitespace before and", "interest at 9 percent on the principal",
     "Interest at 6 percent on the principal,\x1cand 9 percent on the costs."),
    ("rule B: no break inside meanwhile", "the claim of 7 workmen was accepted",
     "The claim of 9 workmen was accepted meanwhile the claim of 7 others was rejected."),
    ("rule B: long s and dotted I are not a break", "the claim of 7 workmen was accepted",
     "The claim of 9 workmen was accepted whereaſ the claim of 7 others was rejected, \u0130n WHİLE 7."),
    ("rule B: number in both clauses", "the claim of 7 workmen was accepted",
     "The claim of 7 workmen was accepted, while the claim of 7 others was rejected."),
]


def _case(cid: str, source: str, proposition: str, paragraph: str) -> dict:
    j = judge_support(proposition, paragraph)
    rule = rule_of(j)
    return {
        "id": cid,
        "source": source,
        "proposition": proposition,
        "paragraph": paragraph,
        "expected": {
            "support": j.support.value,
            "coverage": j.coverage,
            "missing": list(j.missing),
            "sentence": j.sentence,
            "reason": j.reason,
            "rule": rule,
            "verdict": VERDICT_OF_RULE[rule],
        },
    }


VERDICT_OF_RULE = {
    "supports": "entailed",
    "scope_restricted": "scope_restricted",
    "absolute_vs_conditional": "absolute_vs_conditional",
    "dropped_conjunct": "dropped_conjunct",
    "number_predicate": "neutral",
    "low_coverage": "neutral",
    "negation_mismatch": "neutral",
    "negation_other_sentence": "neutral",
    "partial_coverage": "neutral",
}


def rule_of(j: SupportJudgment) -> str:
    """The judge_support rule that produced ``j``, read off its reason (each
    rule writes its own fixed phrase)."""
    if j.support is Support.SUPPORTS:
        return "supports"
    if j.support is Support.DOES_NOT_SUPPORT:
        if " is negated in the best-matching sentence" in j.reason:
            return "negation_mismatch"
        if ", in the sentence that holds '" in j.reason:
            return "negation_other_sentence"
        return "low_coverage"
    if "; proposition restricts scope with '" in j.reason:
        return "scope_restricted"
    if "; proposition uses an absolute (" in j.reason:
        return "absolute_vs_conditional"
    if "' sits in another number's clause, not in the clause of " in j.reason:
        return "number_predicate"
    if "; paragraph conjoins '" in j.reason:
        return "dropped_conjunct"
    return "partial_coverage"


def demo_examples() -> list[dict]:
    """The bundled examples: the JSON array between the markers in demo/examples.js."""
    m = _EXAMPLES.search(EXAMPLES_JS.read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"no /* BEGIN EXAMPLES */ ... /* END EXAMPLES */ block in {EXAMPLES_JS}")
    return json.loads(m.group(1))


def python_whitespace() -> list[int]:
    """Code points Python's ``\\s`` matches (= str.isspace = what str.strip strips)."""
    ws = [c for c in range(0x110000) if re.match(r"\s", chr(c))]
    assert ws == [c for c in range(0x110000) if chr(c).isspace()]
    return ws


def build() -> dict:
    items = {it.item_id: it for it in load_all()}
    cases = []

    for it in sorted(items.values(), key=lambda i: i.item_id):
        if it.perturbation != "T4_UNSUPPORTED":
            continue
        m = _QUOTE.match(it.row.get("evidence") or "")
        p = proposition_of(it.text)
        if m and p:
            cases.append(_case(f"{it.item_id}/recorded-para-{m.group(1)}",
                               f"{it.source_file} (evidence quote)", p, m.group(2)))

    chunks = {}
    for item_id, (path, n) in TEST_RAG_PAIRS.items():
        if path not in chunks:
            chunks[path] = chunk_paragraphs((JUDGMENTS / f"{path}_EN.txt").read_text(encoding="utf-8"))
        text = next(c.text for c in chunks[path] if c.para == n)
        cases.append(_case(f"{item_id}/{path}-para-{n}",
                           f"tests/fixtures/judgments/{path}_EN.txt", proposition_of(items[item_id].text), text))

    for cid, p, path, n in RULE_AB_PAIRS:
        if path not in chunks:
            chunks[path] = chunk_paragraphs((JUDGMENTS / f"{path}_EN.txt").read_text(encoding="utf-8"))
        text = next(c.text for c in chunks[path] if c.para == n)
        cases.append(_case(f"{cid}/{path}-para-{n}", f"tests/fixtures/judgments/{path}_EN.txt", p, text))

    for i, (p, para) in enumerate(TEST_RAG_LITERALS, 1):
        cases.append(_case(f"test_rag-literal-{i}", "tests/test_rag.py", p, para))

    for ex in demo_examples():
        cases.append(_case(f"demo/{ex['id']}", "demo/examples.js", ex["claim"], ex["passage"]))

    for i, (name, p, para) in enumerate(EDGE_CASES, 1):
        cases.append(_case(f"edge-{i:02d}", f"edge case: {name}", p, para))

    # Coverage k/n for every n <= 20: percent rounding (1/8 -> 12%, 3/8 -> 38%)
    # and both thresholds. Words "zqa".."zqt" are content words that do not stem.
    vocab = [f"zq{chr(97 + i)}" for i in range(20)]
    for n in range(1, 21):
        for k in range(n + 1):
            cases.append(_case(f"coverage-{k}-of-{n}", "edge case: coverage grid",
                               " ".join(vocab[:n]), " ".join(vocab[:k]) + "."))

    return {
        "generated_by": "python -m scripts.gen_entailment_conformance",
        "judge": "citebench.rag.judge_support",
        "python_whitespace": python_whitespace(),
        "cases": cases,
    }


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=True, indent=1) + "\n"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    data = build()
    args.out.write_text(render(data), encoding="utf-8")
    print(f"wrote {len(data['cases'])} cases to {args.out}")


if __name__ == "__main__":
    main()
