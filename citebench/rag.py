"""Grounded retrieval (RAG) over judgment text: paragraph chunks, BM25 ranking,
and an extractive grounded verdict.

Two retrieval stages:

1. Case retrieval is ``citebench.resolver`` over the metadata indexes. An SC
   record that carries the metadata ``path`` names its judgment PDF on the
   public S3 mirror (``judgment_pdf_url``). Fetching and PDF-to-text happen in
   ``scripts/run_rag_eval.py``; this module only ever sees text.
2. Chunk retrieval: the judgment text is cut into its own numbered paragraphs
   (``chunk_paragraphs``) and ranked against the cited proposition with the
   resolver's BM25 (``rank_chunks``).

Why paragraph chunks: Indian judgments number their paragraphs, citations
pinpoint them ("para 12"), and the benchmark labels are paragraph-addressed
(REAL_WRONG_PARA asks whether para N exists; UNSUPPORTED is judged on para N).
A fixed token window would split one paragraph across chunks and merge the
tail of one with the head of the next, so a window could not be named by a
paragraph number, and neither question could be answered from it.

The verdict is extractive (``ground``): no language model. It states the
``RuleLabeller`` label, quotes the retrieved paragraph(s) verbatim (PDF line
breaks joined) with their numbers, and says whether the proposition is
supported, by the transparent lexical rules in ``judge_support``.

Chunking rules (``chunk_paragraphs``), for pdftotext output of the Digital
SCR PDFs on the mirror:

- The judgment starts after the "Judgment / Order of the Supreme Court" line
  when there is one (the headnote before it has its own numbering); it ends
  at "Result of the case:" / "Headnotes prepared by:".
- Page furniture is dropped: page numbers, the "[2024] 12 S.C.R." running
  head, "(Digital) Supreme Court Reports", the running case title (any line
  that tops two or more pages), and footnote blocks at the foot of a page
  (a bare footnote number followed by its text).
- A paragraph starts at a line "N." or "N. text" that belongs to the
  judgment's own numbering: the longest run of such lines whose numbers go
  up by 1 (by up to MAX_GAP where a number was lost in extraction). A quoted
  list ("1. Incised wound ..."), a quoted statute section ("147. Income
  escaping assessment") or a quoted paragraph of another judgment does not
  fit that run and stays inside the current paragraph, as do sub-paragraphs
  ("12.1") and list items ("i.", "(a)"). When the run starts at 2, the text
  before it is paragraph 1. A restart at 1 (a separate opinion) is not
  followed.

Pure standard library, no network.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable

from .labeller import Label, LabelDecision, Labeller, RuleLabeller, Support
from .resolver import IndexRecord, MetadataIndex, ResolveResult, tok

S3_PDF_BASE = "https://indian-supreme-court-judgments.s3.amazonaws.com/data/pdf"


def judgment_pdf_url(record: IndexRecord) -> str | None:
    """English judgment PDF on the public S3 mirror, from the SC metadata ``path``.

    ``year=`` is the metadata partition, which is the decision year (in the
    2023 and 2024 metadata every path also starts with that year).
    """
    path = (record.path or "").strip()
    if not path:
        return None
    path = re.sub(r"(?:_EN)?\.pdf$", "", path, flags=re.IGNORECASE)
    m = re.match(r"(\d{4})-", record.decision_date or "") or re.match(r"(\d{4})_", path)
    if not m:
        return None
    return f"{S3_PDF_BASE}/year={m.group(1)}/english/{path}_EN.pdf"


# --- chunking ----------------------------------------------------------------------

@dataclass(frozen=True)
class Chunk:
    para: int
    text: str


_JUDGMENT_START = re.compile(r"^\s*Judgment\s*/\s*Order of the Supreme Court\s*$", re.M)
_JUDGMENT_END = re.compile(r"^\s*(?:Result of the case\s*:|Headnotes prepared by\s*:)", re.M | re.I)
_PARA_START = re.compile(r"^(\d{1,4})\.(?=\s|$)\s*(.*)$")
_BARE_NUMBER = re.compile(r"^\d{1,4}$")
_FURNITURE = (
    _BARE_NUMBER,                                           # page number
    re.compile(r"^\[\d{4}\]\s+\d+\s+S\.\s?C\.\s?R\.(?:\s*:.*)?$"),  # running head
    re.compile(r"^(?:Digital )?Supreme Court Reports$"),
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
FOOTNOTE_MAX_LINES = 8   # a footnote block longer than this is treated as body text
TOP_LINES = 4            # lines at the top of a page that may be furniture
MAX_GAP = 3              # paragraph numbers lost in extraction tolerated between two found


def _pages(text: str) -> list[list[str]]:
    return [[_CONTROL.sub("", ln).strip() for ln in page.split("\n")] for page in text.split("\f")]


def _running_heads(pages: list[list[str]]) -> set[str]:
    """Lines that top two or more pages (e.g. the case title on odd pages)."""
    seen: dict[str, int] = {}
    for page in pages:
        for ln in [x for x in page if x][:TOP_LINES]:
            if not _PARA_START.match(ln):
                seen[ln] = seen.get(ln, 0) + 1
    return {ln for ln, c in seen.items() if c >= 2}


def _strip_page(lines: list[str], heads: set[str]) -> list[str]:
    body = [x for x in lines if x]
    # top: furniture and running heads, contiguous from the top of the page
    i = 0
    while i < min(len(body), TOP_LINES) and (
            body[i] in heads or any(p.match(body[i]) for p in _FURNITURE)):
        i += 1
    body = body[i:]
    # foot: footnote blocks ("1" then its text), from the bottom up
    while True:
        tail = [j for j in range(len(body)) if _BARE_NUMBER.match(body[j])]
        if not tail:
            break
        j = tail[-1]
        block = body[j + 1:]
        if len(block) > FOOTNOTE_MAX_LINES or any(_PARA_START.match(x) for x in block):
            break
        body = body[:j]
    return [x for x in body if not _BARE_NUMBER.match(x)]


def _join(lines: Iterable[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _numbering(nums: list[int]) -> list[int]:
    """Indexes of the judgment's own paragraph numbers among the candidate
    "N." lines: the longest chain in which each number is 1 to MAX_GAP above
    the one before, starting at most at MAX_GAP. Quoted lists, statute
    sections and quoted paragraphs of other judgments do not fit the chain;
    a number lost in extraction (no "N." line) costs one gap, not the chain.
    Ties go to the nearer predecessor (a quoted "6." right after "5." loses
    to the judgment's own "6." further on) and to the chain that ends later."""
    best: list[tuple[int, int]] = []          # (chain length, previous index)
    for i, n in enumerate(nums):
        cand = (1, -1) if n <= MAX_GAP else (0, -1)
        for j in range(i):
            if 1 <= n - nums[j] <= MAX_GAP and best[j][0] and best[j][0] + 1 >= cand[0]:
                cand = (best[j][0] + 1, j)
        best.append(cand)
    if not best or not max(b[0] for b in best):
        return []
    i = max(range(len(best)), key=lambda k: (best[k][0], k))
    chain = []
    while i >= 0:
        chain.append(i)
        i = best[i][1]
    return chain[::-1]


def chunk_paragraphs(text: str) -> list[Chunk]:
    """Numbered paragraphs of one judgment, in order (see module docstring)."""
    start = _JUDGMENT_START.search(text)
    if start:
        text = text[start.end():]
    end = _JUDGMENT_END.search(text)
    if end:
        text = text[:end.start()]
    pages = _pages(text)
    heads = _running_heads(pages)
    lines = [ln for page in pages for ln in _strip_page(page, heads)]

    cands = [(k, _PARA_START.match(ln)) for k, ln in enumerate(lines)]
    cands = [(k, m) for k, m in cands if m]
    chain = [cands[i] for i in _numbering([int(m.group(1)) for _, m in cands])]
    chunks = []
    for c, (k, m) in enumerate(chain):
        stop = chain[c + 1][0] if c + 1 < len(chain) else len(lines)
        chunks.append(Chunk(int(m.group(1)), _join([m.group(2), *lines[k + 1:stop]])))
    if chunks and chunks[0].para == 2 and chain[0][0] > 0:
        # "1." lost in extraction: the text before "2." is paragraph 1.
        chunks.insert(0, Chunk(1, _join(lines[:chain[0][0]])))
    return chunks


# --- ranking -----------------------------------------------------------------------

def rank_chunks(chunks: list[Chunk], query: str) -> list[tuple[Chunk, float]]:
    """Chunks by BM25 score for ``query``, best first; chunks sharing no token
    with the query are left out. Same BM25 as the resolver (k1=1.5, b=0.75):
    the chunks are indexed as one-judgment ``MetadataIndex`` with the
    paragraph text as the BM25 text, so IDF is over that judgment's paragraphs.
    """
    idx = MetadataIndex.from_records(
        (IndexRecord(title=c.text or "-") for c in chunks), name="paragraphs")
    return [(chunks[i], s) for i, s in idx.search(query, k=len(chunks))]


# --- proposition support -----------------------------------------------------------

_PROPOSITION = re.compile(r'cited for the proposition that\s+["“](?P<p>[^"”]+)["”]')


def proposition_of(text: str) -> str | None:
    """The proposition a citation is offered for, when the text gives one."""
    m = _PROPOSITION.search(text or "")
    return m.group("p").strip() if m else None


STOPWORDS = frozenset("""
a an the and or but if of to in on at by for with from as into onto upon over under
about after before between during within against this that these those it its is
are was were be been being has have had do does did shall will would should may might
must can could which who whom whose what when where while there their them they he she
his her him we our us i you your any all each such so than then also very same other
""".split())
NEGATIONS = frozenset("""
not no never nor neither none nothing nobody cannot without didn doesn don isn wasn
weren aren hasn haven hadn won wouldn shouldn couldn
""".split())

# Scope-restricting qualifiers: proposition narrows the paragraph's claim.
SCOPE_RESTRICTORS = frozenset({"only", "solely", "merely", "exclusively", "just"})

# Absolute negators that go beyond a simple "not" / "did not".
ABSOLUTE_NEGATORS = frozenset({"never", "always", "every", "none", "no"})

# Conditional or exception markers that weaken an absolute claim.
CONDITIONAL_MARKERS = frozenset({
    "if", "however", "unless", "except", "provided", "subject",
    "notwithstanding", "although", "though",
})
SUPPORTS_COVERAGE = 0.8   # share of the proposition's content words found in the paragraph
PARTIAL_COVERAGE = 0.5


def _stem(t: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def content_tokens(text: str) -> set[str]:
    return {_stem(t) for t in tok(text) if t not in STOPWORDS and t not in NEGATIONS}


# "No." as the numero abbreviation of a case or party number, not the word
# "no": "CRLM No.67668", "Criminal Appeal No. 1348 of 2014", "respondent No. 1",
# "SLP (C) No(s). 880", and, undotted, "Diary No 11805" when "No" is
# capitalised and follows a word on the same sentence (so a sentence-initial
# "No 2 ..." and a lowercase "no 2 ..." stay negations). The dotted form needs a
# digit right after the dot, so "No. The appeal fails." and "no." at a sentence
# end stay negations. When unsure the word is kept as a negation: a missed case
# number costs a false DOES_NOT_SUPPORT, a missed negation a false SUPPORTS.
# ASCII classes, not \b and \d, so that demo/entailment.js matches it exactly.
_CASE_NUMBER_NO = re.compile(
    r"(?<![A-Za-z0-9_])[Nn][Oo](?:\([Ss]\))?\.\s*(?=[0-9])"
    r"|(?<=[A-Za-z0-9)\]])\s+N[Oo](?:\([Ss]\))?\s+(?=[0-9])"
)


# Negations that do not deny the claim around them ("Rule A" fix, 3rd pass).
# A negation word is left out of the negation rules when it is part of:
# - "not only ... (but also)": additive, it asserts both parts;
# - an affirming negation of doubt: "no doubt", "no manner of doubt", "without
#   any hesitation", "no reason to doubt" ("no"/"without" and, within the next
#   AFFIRM_WINDOW tokens, a word of doubt), and the passive "cannot be denied",
#   "not be doubted", "cannot be overemphasised";
# - a restrictive phrase that names what is the case: "nothing but X",
#   "nothing short of X", "nothing less than X", "nothing other than X",
#   "nothing else but X", "none other than X".
# The verb forms "did not dispute", "did not deny" stay negations: they deny an
# act of a party, and the proposition may be about that act.
AFFIRM_WINDOW = 3
DOUBT_NOUNS = frozenset({"doubt", "doubts", "hesitation"})
DOUBT_PARTICIPLES = frozenset({
    "denied", "disputed", "doubted", "gainsaid", "overemphasised", "overemphasized",
    "overstated", "questioned"})
RESTRICTIVE_AFTER_NOTHING = frozenset({"but", "short", "less", "other", "else"})


def _neutral_negation(toks: list[str], i: int) -> bool:
    """Whether the negation word toks[i] is one of the affirming constructions above."""
    t = toks[i]
    nxt = toks[i + 1] if i + 1 < len(toks) else ""
    if t == "not" and nxt == "only":
        return True
    if t in ("no", "without") and any(w in DOUBT_NOUNS for w in toks[i + 1:i + 1 + AFFIRM_WINDOW]):
        return True
    if t in ("not", "cannot") and nxt == "be" and i + 2 < len(toks) and toks[i + 2] in DOUBT_PARTICIPLES:
        return True
    if t == "nothing" and nxt in RESTRICTIVE_AFTER_NOTHING:
        return True
    if t == "none" and nxt == "other" and i + 2 < len(toks) and toks[i + 2] == "than":
        return True
    return False


def _negation_tokens(text: str) -> list[str]:
    """Tokens of ``text`` for the negation rules, with case-number "No." left
    out and the negation words of the affirming constructions above replaced
    by "" (so that positions are kept)."""
    toks = tok(_CASE_NUMBER_NO.sub(" ", str(text or "")))
    return ["" if t in NEGATIONS and _neutral_negation(toks, i) else t
            for i, t in enumerate(toks)]


def _negated(text: str) -> bool:
    return any(t in NEGATIONS for t in _negation_tokens(text))


# Abbreviations a sentence does not end at: "Ors. v. H.N. Rai", "Rs. 5", "No. 3".
_ABBREV = frozenset("""
v vs ors anr no nos rs sr jr adv advs dr mr ms mrs smt shri sh hon ltd pvt co corp
art arts sec secs s ss cl r rr o ch para paras vol ed etc viz ie eg i e al cf j jj cj
""".split())


def _sentences(text: str) -> list[str]:
    """Split at ". ", "; ", "? ", "! " before a capital or an opening quote,
    except after a legal abbreviation or an initial."""
    out, start = [], 0
    for m in re.finditer(r"[.;?!]\s+(?=[A-Z(\"“‘'])", text):
        prev = re.search(r"([A-Za-z]+)\.$", text[start:m.start() + 1])
        if prev and (prev.group(1).lower() in _ABBREV or len(prev.group(1)) == 1):
            continue
        out.append(text[start:m.end()].strip())
        start = m.end()
    out.append(text[start:].strip())
    return [x for x in out if x]


@dataclass(frozen=True)
class SupportJudgment:
    support: Support
    coverage: float                 # share of proposition content words in the paragraph
    missing: tuple[str, ...]        # proposition content words not in the paragraph (stems)
    sentence: str                   # paragraph sentence that best covers the proposition
    reason: str


def _scope_restricted(proposition: str, paragraph: str) -> str | None:
    """A scope-restricting word in the proposition that the paragraph lacks."""
    ptoks = set(tok(proposition))
    atoks = set(tok(paragraph))
    extra = ptoks & SCOPE_RESTRICTORS - atoks
    return sorted(extra)[0] if extra else None


def _absolute_vs_conditional(proposition: str, best_sentence: str) -> str | None:
    """An absolute negator in the proposition whose force the paragraph
    weakens with a conditional or exception clause."""
    ptoks = set(_negation_tokens(proposition))
    stoks = set(tok(best_sentence))
    absolutes = ptoks & ABSOLUTE_NEGATORS
    conditionals = stoks & CONDITIONAL_MARKERS
    if absolutes and conditionals:
        return f"'{sorted(absolutes)[0]}' vs '{sorted(conditionals)[0]}'"
    return None


def _dropped_conjunct(proposition: str, best_sentence: str) -> str | None:
    """A number or section reference in the best-matching sentence that the
    proposition conjoins with but omits (e.g. 'Sections 148 and 302' cited
    as 'Section 302')."""
    stoks = tok(best_sentence)
    ptoks_set = set(tok(proposition))
    # Find "X and Y" patterns where X and Y look like numbers/section refs
    for i, t in enumerate(stoks):
        if t != "and" or i == 0 or i >= len(stoks) - 1:
            continue
        before = stoks[i - 1]
        after = stoks[i + 1]
        if not (before.isdigit() or after.isdigit()):
            continue
        b_in = before in ptoks_set
        a_in = after in ptoks_set
        if b_in != a_in:
            dropped = before if not b_in else after
            return dropped
    return None


# How far a negation reaches, for rule A: the next NEGATION_SCOPE content words
# after it in the sentence. Words that start with a capital letter (names,
# "Court") and numbers do not count towards the limit, so that a list of names
# ("has not been opposed by Mr Kapil Sibal and Mr Vijay Hansaria, senior counsel")
# does not end the reach before the noun it qualifies.
NEGATION_SCOPE = 5
_CAPITALISED = re.compile(r"^[^A-Za-z0-9]*[A-Z]")


def _negation_reach(sentence: str) -> set[str]:
    """Stems of the words that an (affirming-construction-free) negation of
    ``sentence`` reaches: from the word after each negation, until
    NEGATION_SCOPE countable content words have been seen or the sentence ends."""
    words = []                                   # (token, capitalised)
    for w in _CASE_NUMBER_NO.sub(" ", str(sentence or "")).split():
        cap = bool(_CAPITALISED.match(w))
        words.extend((t, cap) for t in tok(w))
    toks = [t for t, _ in words]
    reach: set[str] = set()
    for i, t in enumerate(toks):
        if t not in NEGATIONS or _neutral_negation(toks, i):
            continue
        seen = 0
        for t2, cap in words[i + 1:]:
            if seen >= NEGATION_SCOPE:
                break
            if t2 in STOPWORDS or t2 in NEGATIONS:
                continue
            reach.add(_stem(t2))
            if not cap and not t2.isdigit():
                seen += 1
    return reach


def _negated_elsewhere(proposition: str, prop: set[str], sents: list[str],
                       best: str) -> str | None:
    """Rule A, negation across sentences: when the proposition is not negated,
    a sentence of the paragraph other than the best-matching one that holds a
    proposition content word the best sentence lacks, within the reach of one
    of its negations (``_negation_reach``): "The appeals are dismissed. There
    shall be no order as to costs." cited as "dismissed with costs". Only the
    sentence that holds the most of the lacking words is looked at (the first
    of equals, in paragraph order): that is where the rest of the proposition
    comes from. Returns the reached word, the first in sorted order.

    The word has to be reached by the negation, not only to share its
    sentence: "the detenue is not entitled to any relief" does not negate
    "detenue", which stands before the negation.

    Only this direction is checked. The other one (a negated proposition and
    an unnegated other sentence) cannot add a contradiction once the best
    sentence matched the proposition's negation, and it misfires on faithful
    text whose subject sits in an earlier sentence ("The Tribunal heard
    counsel. It held that a notice issued without hearing ... is invalid")."""
    if _negated(proposition):
        return None
    lacking = prop - content_tokens(best)
    skip = sents.index(best) if best in sents else -1
    others = [s for k, s in enumerate(sents) if k != skip and lacking & content_tokens(s)]
    if not others:
        return None
    source = max(others, key=lambda s: len(lacking & content_tokens(s)))
    held = sorted(lacking & content_tokens(source) & _negation_reach(source))
    return held[0] if held else None


# A proposition of two parts ("X, and that Y"; "X; Y"; "X, but Y"; "X, while Y";
# "X, whereas Y") is checked for negation part by part, each part against its
# own best-matching sentence. ASCII classes, not re.I, so that
# demo/entailment.js matches it exactly.
_PART_BREAK = re.compile(
    r",\s*[Aa][Nn][Dd]\s+[Tt][Hh][Aa][Tt]\s+|\s+[Aa][Nn][Dd]\s+[Tt][Hh][Aa][Tt]\s+|;\s*"
    r"|,\s*(?:[Bb][Uu][Tt]|[Ww][Hh][Ii][Ll][Ee]|[Ww][Hh][Ee][Rr][Ee][Aa][Ss])\s+")
MIN_PART_WORDS = 3


def _parts(proposition: str) -> list[str]:
    """The parts of a two-part (or longer) proposition, or [proposition] when
    it has one part or a part would have under MIN_PART_WORDS content words."""
    parts = [x for x in _PART_BREAK.split(proposition) if x.strip()]
    if len(parts) < 2 or any(len(content_tokens(x)) < MIN_PART_WORDS for x in parts):
        return [proposition]
    return parts


def _best_sentence(ptoks: set[str], sents: list[str]) -> str:
    return max(sents, key=lambda s: (len(ptoks & content_tokens(s)), -len(s)))


def _polarity_checks(proposition: str, best: str, sents: list[str]) -> list[tuple[str, str, str]]:
    """What rule 2 compares: (proposition text, paragraph sentence, where),
    in order. A one-part proposition is compared, whole, with the best
    sentence. Each part of a longer one (``_parts``) goes with its own best
    sentence; the parts that go with the same sentence are compared with it
    together (joined by a space), so that "X does not apply, but rather Y",
    which comes from one sentence, is not split. When every part goes with
    one sentence, the whole proposition is compared with the best sentence."""
    parts = _parts(proposition)
    groups: dict[str, list[str]] = {}
    for part in parts:
        groups.setdefault(_best_sentence(content_tokens(part), sents), []).append(part)
    if len(groups) < 2:
        return [(proposition, best, "")]
    n = len(groups)
    return [(" ".join(ps), s, f" for part {k} of {n} of the proposition")
            for k, (s, ps) in enumerate(groups.items(), 1)]


# --- rule B: numbers and what they go with ----------------------------------------
#
# A number in the text is a "mention": its value, its unit and the words next to
# it. The value is the same for "10 weeks", "ten weeks"; "Rs. 10,00,000",
# "Rupees ten lakhs" and "₹10 lakh"; "05.09.2023" and "5th September, 2023".
# The unit says what the number counts: the word after it ("weeks", "hectares",
# "workmen"), a currency before it ("Rs", "₹", "Rupees"), a label before it
# ("Section", "Article", "para", "No": "§section" and so on), "date", "yyyy" for
# a bare year, or "" (a bare number). A labelled number or a bare year names a
# provision, a party or a statute ("Evidence Act, 1872"), not a quantity, and
# these and bare numbers are compared with nothing: they are left to the
# dropped-conjunct and missing-number rules. A month ("March 2010") is the same
# value as a day in it. Two mentions are compared only when
# their units are the same. Each mention keeps, per side, up to NUMBER_CONTEXT
# content words read outward from it inside its sentence, stopping at another
# mention, so that which predicate a number belongs to does not depend on
# punctuation. A restatement of the same amount right after it ("Rs.10,00,000/-
# (Rupees ten lakhs only)") is one mention, and a "per month" or "per annum"
# after a unit belongs to the mention.
NUMBER_CONTEXT = 3
NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
NUMBER_WORDS.update({w: 10 * i for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
MULTIPLIERS = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000,
               "lac": 100000, "lacs": 100000, "crore": 10 ** 7, "crores": 10 ** 7,
               "million": 10 ** 6, "billion": 10 ** 9}
MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december"
    .split(), 1)}
CURRENCY = frozenset({"rs", "rupees", "rupee", "inr"})
NUMBER_LABELS = frozenset("""
section sections article articles para paras paragraph paragraphs rule rules clause clauses
order no nos item items schedule chapter regulation regulations form exhibit
""".split())
_NUMBER_NOISE = frozenset({"only", "st", "nd", "rd", "th", "percent", "per"})
# Tokens for the number rule, on the lowercased text: a numeric date, a number
# with Indian or Western digit grouping, a plain or decimal number, an ordinal,
# a word. ASCII classes so that demo/entailment.js matches it exactly.
_NUMBER_TOKEN = re.compile(
    r"(?<![a-z0-9])[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}(?![0-9])"
    r"|(?<![a-z0-9])[0-9]{1,3}(?:,[0-9]{2})*,[0-9]{3}(?![0-9])"
    r"|(?<![a-z0-9])[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])"
    r"|[0-9]+(?:\.[0-9]+)?(?:st|nd|rd|th)?(?![a-z0-9])"
    r"|[a-z0-9]+")


@dataclass(frozen=True)
class NumberMention:
    value: str
    unit: str
    text: str                        # the mention's tokens, joined by spaces
    left: tuple[str, ...]            # stems, nearest first
    right: tuple[str, ...]


def _is_number_word(t: str) -> bool:
    return t in NUMBER_WORDS or t in MULTIPLIERS


def _context_word(t: str) -> bool:
    return (len(t) > 1 and t.isalpha() and t not in STOPWORDS and t not in NEGATIONS and not _is_number_word(t)
            and t not in MONTHS and t not in CURRENCY and t not in _NUMBER_NOISE)


def _number_tokens(text: str) -> list[str]:
    text = str(text or "").replace("₹", " rs ").replace("%", " percent ").lower()
    return _NUMBER_TOKEN.findall(text.replace("per cent", "percent"))


def _plain_number(t: str) -> str | None:
    """The value of a numeric token (no date): '10,00,000' -> '1000000', '05' -> '5',
    '18th' -> '18', '9.5' -> '9.5'."""
    t = re.sub(r"(?:st|nd|rd|th)$", "", t)
    if re.fullmatch(r"[0-9]+(?:,[0-9]+)*", t):
        return str(int(t.replace(",", "")))
    if re.fullmatch(r"[0-9]+\.[0-9]+", t):
        return t
    return None


def _date_value(d: int, m: int, y: int) -> str | None:
    if 1 <= d <= 31 and 1 <= m <= 12:
        return f"{y:04d}-{m:02d}-{d:02d}"
    return None


def _mentions(sentence: str) -> list[NumberMention]:
    toks = _number_tokens(sentence)
    raw = []                                     # [start, end, value, kind]
    i = 0
    while i < len(toks):
        t = toks[i]
        m = re.fullmatch(r"([0-9]{1,2})[./-]([0-9]{1,2})[./-]([0-9]{4})", t)
        if m:
            v = _date_value(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if v:
                raw.append([i, i, v, "date"])
            i += 1
            continue
        v = _plain_number(t)
        if v is not None:
            # "5th September, 2023", "5 September 2023": a date
            if (i + 2 < len(toks) and toks[i + 1] in MONTHS and re.fullmatch(r"[0-9]{4}", toks[i + 2])
                    and "." not in v):
                dv = _date_value(int(v), MONTHS[toks[i + 1]], int(toks[i + 2]))
                if dv:
                    raw.append([i, i + 2, dv, "date"])
                    i += 3
                    continue
            end = i
            if "." not in v and not t[-1].isalpha() and i + 1 < len(toks) and toks[i + 1] in MULTIPLIERS:
                v = str(int(v) * MULTIPLIERS[toks[i + 1]])
                end = i + 1
            raw.append([i, end, v, "num"])
            i = end + 1
            continue
        if t in MONTHS and i + 1 < len(toks) and re.fullmatch(r"[0-9]{4}", toks[i + 1]):
            raw.append([i, i + 1, f"{int(toks[i + 1]):04d}-{MONTHS[t]:02d}", "date"])
            i += 2
            continue
        if t in NUMBER_WORDS:                    # "ten", "sixty five", "ten lakhs", "two hundred"
            total, cur, j = 0, NUMBER_WORDS[t], i + 1
            while j < len(toks) and _is_number_word(toks[j]):
                w = toks[j]
                if w in NUMBER_WORDS:
                    cur += NUMBER_WORDS[w]
                elif w == "hundred":
                    cur *= 100
                else:
                    total += cur * MULTIPLIERS[w]
                    cur = 0
                j += 1
            raw.append([i, j - 1, str(total + cur), "word"])
            i = j
            continue
        i += 1

    spans = []                                   # [start, end, value, unit]
    for a, b, v, kind in raw:
        unit = ""
        nxt = toks[b + 1] if b + 1 < len(toks) else ""
        prev = toks[a - 1] if a > 0 else ""
        if kind == "date":
            unit = "date"
        elif prev in CURRENCY:
            unit, a = "rs", a - 1
        elif prev in NUMBER_LABELS:
            unit, a = "§" + _stem(prev), a - 1
        elif nxt in CURRENCY:
            unit, b = "rs", b + 1
        elif kind == "num" and a == b and re.fullmatch(r"(?:18|19|20)[0-9]{2}", toks[a]):
            unit = "yyyy"                        # a bare year, "of 2019 filed"
        elif nxt == "percent" or _context_word(nxt):
            unit, b = _stem(nxt), b + 1
        if kind == "word" and not unit:
            continue                             # "one of", "two or three": not a quantity
        if unit and b + 2 < len(toks) and toks[b + 1] == "per" and toks[b + 2].isalpha():
            b += 2                               # "Rs 35,000 per month", "12% per annum"
        if spans and spans[-1][1] == a - 1 and spans[-1][2] == v and (
                spans[-1][3] == unit or not unit or not spans[-1][3]):
            spans[-1][1] = b                     # a restatement of the same amount
            spans[-1][3] = spans[-1][3] or unit
            continue
        spans.append([a, b, v, unit])

    inside = {}
    for k, (a, b, _, _) in enumerate(spans):
        for j in range(a, b + 1):
            inside[j] = k
    out = []
    for k, (a, b, v, unit) in enumerate(spans):
        sides = []
        for rng in (range(a - 1, -1, -1), range(b + 1, len(toks))):
            ctx = []
            for j in rng:
                if j in inside or len(ctx) >= NUMBER_CONTEXT:
                    break
                if _context_word(toks[j]):
                    ctx.append(_stem(toks[j]))
            sides.append(tuple(ctx))
        out.append(NumberMention(v, unit, " ".join(toks[a:b + 1]), sides[0], sides[1]))
    return out


def _same_value(a: str, b: str) -> bool:
    """Equal values; a month ("2010-03") is also the same as a day in it ("2010-03-29")."""
    return a == b or a.startswith(b + "-") or b.startswith(a + "-")


def _misbound_number(proposition: str, sents: list[str]) -> tuple[str, str, str] | None:
    """Rule B, a number bound to the wrong words. For each number mention of
    the proposition (``_mentions``), its anchors are the nearest content word
    on its left and the nearest on its right. Paragraph mentions of the same
    unit are split into those with the same value and those with another. The
    rule fires when no same-value mention has an anchor on the same side
    within its context, and a mention with another value does: "paid to the
    appellants within ten weeks" against "to be paid to the appellants within
    eight weeks ... Proof of payment ... within ten weeks"; "land admeasuring 69
    hectares" against "land admeasuring 335 hectares to which an additional
    component of 69 hectares". Sentences of the paragraph are all searched.

    A proposition number with no unit of its own ("agreed to pay 15,000")
    takes the unit of the paragraph mentions of the same value, when they
    have one unit. Returns (anchor word, other mention, proposition mention)
    for the first hit: proposition mentions in order, left anchor before
    right, paragraph mentions in order."""
    para = [m for s in sents for m in _mentions(s)]
    for pm in (m for s in (_sentences(proposition) or [proposition]) for m in _mentions(s)):
        unit = pm.unit
        if not unit:
            units = {q.unit for q in para if _same_value(q.value, pm.value)}
            if len(units) != 1:
                continue
            unit = units.pop()
        if not unit or unit.startswith("§") or unit == "yyyy":
            continue
        same = [q for q in para if q.unit == unit and _same_value(q.value, pm.value)]
        other = [q for q in para if q.unit == unit and not _same_value(q.value, pm.value)]
        if not other:
            continue
        anchors = [(w, "left") for w in pm.left[:1]] + [(w, "right") for w in pm.right[:1]]

        def hits(q: NumberMention) -> list[str]:
            return [w for w, side in anchors if w in (q.left if side == "left" else q.right)]

        if any(hits(q) for q in same):
            continue
        for q in other:
            h = hits(q)
            if h:
                return h[0], q.text, pm.text
    return None


def judge_support(proposition: str, paragraph: str) -> SupportJudgment:
    """Lexical support of ``proposition`` by ``paragraph``, by fixed rules:

    1. under PARTIAL_COVERAGE of the proposition's content words in the
       paragraph: DOES_NOT_SUPPORT (the paragraph is about something else);
    2. negation in one of proposition / best-matching sentence but not the
       other: DOES_NOT_SUPPORT (the paragraph says the opposite). A
       proposition of two or more parts ("X, and that Y") is compared part
       by part, each with its own best sentence (``_polarity_checks``);
    3. scope-restricting qualifier in the proposition absent from the
       paragraph ("only", "solely", etc.): PARTIAL;
    4. absolute negator in the proposition ("never", "always") weakened by
       a conditional in the best-matching sentence ("if", "however"): PARTIAL;
    5. a number of the proposition whose nearest words go, in the paragraph,
       with another number of the same unit and with no mention of its own
       value (``_misbound_number``; written numbers, amounts and dates
       included, across sentences): PARTIAL;
    6. a number/section reference in the best-matching sentence conjoined
       with another number that the proposition drops: PARTIAL;
    7. under SUPPORTS_COVERAGE, or a number in the proposition missing from
       the paragraph: PARTIAL;
    8. otherwise SUPPORTS.

    Rule 2 also looks past the best-matching sentence when the proposition
    is not negated: the other sentence that holds most of the proposition
    words the best sentence lacks gives DOES_NOT_SUPPORT when one of its
    negations reaches such a word (``_negated_elsewhere``).

    The negation rules (2 and 4) skip negations that affirm: "not only",
    "no doubt", "no hesitation", "cannot be denied", "nothing but", "none
    other than" (``_neutral_negation``).
    """
    prop = content_tokens(proposition)
    para = content_tokens(paragraph)
    found = prop & para
    coverage = len(found) / len(prop) if prop else 0.0
    missing = tuple(sorted(prop - para))
    sents = _sentences(paragraph) or [paragraph]
    best = _best_sentence(prop, sents)
    pct = f"{coverage:.0%} of the proposition's content words are in the paragraph"
    numbers = sorted(t for t in prop if t.isdigit() and t not in para)

    if coverage < PARTIAL_COVERAGE:
        return SupportJudgment(Support.DOES_NOT_SUPPORT, coverage, missing, best,
                               f"only {pct}")
    for text, pbest, where in _polarity_checks(proposition, best, sents):
        if _negated(text) != _negated(pbest):
            side = "paragraph" if _negated(pbest) else "proposition"
            return SupportJudgment(Support.DOES_NOT_SUPPORT, coverage, missing, best,
                                   f"{pct}, but only the {side} is negated in the best-matching "
                                   f"sentence{where}")
    word = _negated_elsewhere(proposition, prop, sents, best)
    if word:
        return SupportJudgment(Support.DOES_NOT_SUPPORT, coverage, missing, best,
                               f"{pct}, but only the paragraph is negated, in the sentence "
                               f"that holds '{word}'")

    # Qualifier/scope fidelity rules (new).
    scope = _scope_restricted(proposition, paragraph)
    if scope:
        return SupportJudgment(Support.PARTIAL, coverage, missing, best,
                               f"{pct}; proposition restricts scope with '{scope}' absent from the paragraph")

    if _negated(proposition) and _negated(best):
        abs_cond = _absolute_vs_conditional(proposition, best)
        if abs_cond:
            return SupportJudgment(Support.PARTIAL, coverage, missing, best,
                                   f"{pct}; proposition uses an absolute ({abs_cond}) but the paragraph qualifies it")

    misbound = _misbound_number(proposition, sents)
    if misbound:
        word, theirs, ours = misbound
        return SupportJudgment(Support.PARTIAL, coverage, missing, best,
                               f"{pct}; in the paragraph '{word}' goes with '{theirs}', "
                               f"not with '{ours}'")

    dropped = _dropped_conjunct(proposition, best)
    if dropped:
        return SupportJudgment(Support.PARTIAL, coverage, missing, best,
                               f"{pct}; paragraph conjoins '{dropped}' which the proposition drops")

    if coverage < SUPPORTS_COVERAGE or numbers:
        why = f"number(s) {', '.join(numbers)} not in the paragraph" if numbers else "some words missing"
        return SupportJudgment(Support.PARTIAL, coverage, missing, best, f"{pct}; {why}")
    return SupportJudgment(Support.SUPPORTS, coverage, missing, best, pct)


# --- grounded verdict --------------------------------------------------------------

@dataclass(frozen=True)
class GroundedVerdict:
    text: str                                   # the citation as given
    decision: LabelDecision
    record: IndexRecord | None                  # resolved judgment
    cited_para: int | None
    max_para: int | None                        # last numbered paragraph; None: no text
    proposition: str | None
    cited: Chunk | None                         # the cited paragraph, if it exists
    ranked: tuple[tuple[Chunk, float], ...]     # BM25 over paragraphs for the proposition
    support: SupportJudgment | None

    @property
    def best(self) -> tuple[Chunk, float] | None:
        return self.ranked[0] if self.ranked else None

    @property
    def quotes(self) -> tuple[Chunk, ...]:
        """Paragraphs the verdict quotes: the cited one, then BM25's top
        paragraph for the proposition when that is a different one."""
        out = [self.cited] if self.cited else []
        if self.best and (self.cited is None or self.best[0].para != self.cited.para):
            out.append(self.best[0])
        return tuple(out)

    def render(self) -> str:
        d = self.decision
        sub = f" ({d.support.value})" if d.support and d.label is Label.UNSUPPORTED else ""
        L = [f"Verdict: {d.label.value}{sub}: {d.reason}.", f"Citation: {self.text}"]
        if self.record:
            ref = "; ".join(x for x in (self.record.citation, self.record.case_id) if x)
            L.append(f"Retrieved case: {self.record.title}" + (f" ({ref})" if ref else ""))
        else:
            L.append("Retrieved case: none")
        if self.max_para is not None:
            L.append(f"Judgment text: {self.max_para} numbered paragraphs.")
        elif self.record:
            L.append("Judgment text: not available, so no paragraph was checked.")
        if self.cited_para is not None and self.max_para is not None and self.cited is None:
            L.append(f"Cited para {self.cited_para}: not in the judgment.")
        for c in self.quotes:
            role = "cited" if c is self.cited else "best match for the proposition"
            L.append(f"¶{c.para} ({role}): \"{c.text}\"")
        if self.proposition:
            L.append(f"Proposition: \"{self.proposition}\"")
            if self.support:
                word = {Support.SUPPORTS: "yes", Support.PARTIAL: "partly",
                        Support.DOES_NOT_SUPPORT: "no"}[self.support.support]
                L.append(f"Supported by ¶{self.cited_para}: {word} "
                         f"({self.support.support.value}; {self.support.reason}).")
            else:
                L.append("Supported: not judged (no paragraph text).")
        return "\n".join(L)


def ground(result: ResolveResult, chunks: list[Chunk] | None, *, cited_para: int | None = None,
           proposition: str | None = None, labeller: Labeller | None = None) -> GroundedVerdict:
    """Compose the grounded verdict for one resolved citation.

    ``chunks`` are the judgment's paragraphs, or None when its text was not
    retrieved (then the paragraph and the proposition stay unchecked and the
    labeller says UNVERIFIABLE). ``cited_para`` defaults to the parsed one;
    ``proposition`` to the one in the citation text.
    """
    labeller = labeller or RuleLabeller()
    cited_para = cited_para if cited_para is not None else result.parsed.paragraph
    proposition = proposition if proposition is not None else proposition_of(result.parsed.raw)

    max_para = chunks[-1].para if chunks else None
    by_num = {c.para: c for c in chunks or ()}
    cited = by_num.get(cited_para) if cited_para is not None else None
    para_exists = None if max_para is None or cited_para is None else cited_para <= max_para
    ranked = tuple(rank_chunks(chunks, proposition)) if chunks and proposition else ()
    support = judge_support(proposition, cited.text) if proposition and cited else None

    res = result.to_resolution(para_exists=para_exists, proposition_given=bool(proposition),
                               support=support.support if support else None)
    if cited_para is not None and res.cited_para is None:
        res = replace(res, cited_para=cited_para)
    return GroundedVerdict(result.parsed.raw, labeller.label(res), result.record, cited_para,
                           max_para, proposition, cited, ranked, support)
