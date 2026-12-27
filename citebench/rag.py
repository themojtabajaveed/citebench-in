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


def _negation_tokens(text: str) -> list[str]:
    """Tokens of ``text`` for the negation rules, with case-number "No." left out."""
    return tok(_CASE_NUMBER_NO.sub(" ", str(text or "")))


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


def _negated_elsewhere(proposition: str, prop: set[str], sents: list[str],
                       best: str) -> str | None:
    """Rule A, negation across sentences: when the proposition is not negated,
    a sentence of the paragraph other than the best-matching one that holds a
    proposition content word the best sentence lacks, and is negated ("The
    appeals are dismissed. There shall be no order as to costs." cited as
    "dismissed with costs"). Returns that word (the first in sorted order) for
    the first such sentence, in paragraph order.

    Only this direction is checked. The other one (a negated proposition and
    an unnegated other sentence) cannot add a contradiction once the best
    sentence matched the proposition's negation, and it misfires on faithful
    text whose subject sits in an earlier sentence ("The Tribunal heard
    counsel. It held that a notice issued without hearing ... is invalid")."""
    if _negated(proposition):
        return None
    lacking = prop - content_tokens(best)
    skip = sents.index(best) if best in sents else -1
    for k, s in enumerate(sents):
        if k == skip:
            continue
        held = sorted(lacking & content_tokens(s))
        if held and _negated(s):
            return held[0]
    return None


# Clause breaks for the number rule: "while", "whereas", ";" and ", and".
# ASCII classes, not \b and re.I, so that demo/entailment.js matches it exactly.
_CLAUSE_BREAK = re.compile(
    r"(?<![A-Za-z0-9_])(?:[Ww][Hh][Ii][Ll][Ee]|[Ww][Hh][Ee][Rr][Ee][Aa][Ss])(?![A-Za-z0-9_])"
    r"|;|,\s+[Aa][Nn][Dd](?![A-Za-z0-9_])"
)


def _clauses(text: str) -> list[str]:
    return _CLAUSE_BREAK.split(text)


def _neighbours(tokens: list[str], i: int) -> list[str]:
    """The nearest word on each side of tokens[i] that is not a stopword, a
    negation or a number, stemmed: left first, then right."""
    out = []
    for rng in (range(i - 1, -1, -1), range(i + 1, len(tokens))):
        for j in rng:
            t = tokens[j]
            if t not in STOPWORDS and t not in NEGATIONS and not t.isdigit():
                out.append(_stem(t))
                break
    return out


def _misbound_number(proposition: str, sents: list[str]) -> tuple[str, str] | None:
    """Rule B, a number bound to its predicate. For each number of the
    proposition that a paragraph sentence also has, that sentence is split
    into clauses (``_CLAUSE_BREAK``). If a word next to the number in the
    proposition's own clause is in none of the clauses that hold the number,
    but is in a clause that holds another number, the proposition has moved
    the number to another predicate ("the claim of 53 workmen was accepted,
    while the claim of 42 others was rejected" cited as "42 workmen ... were
    accepted"). Returns (word, number) for the first hit:
    numbers in sorted order, then sentences in paragraph order, then the
    proposition's occurrences of the number, left word before right."""
    pclauses = [tok(c) for c in _clauses(proposition)]
    numbers = sorted({t for c in pclauses for t in c if t.isdigit()})
    for n in numbers:
        words = [w for c in pclauses for i, t in enumerate(c) if t == n
                 for w in _neighbours(c, i)]
        for s in sents:
            clauses = [tok(c) for c in _clauses(s)]
            own = [c for c in clauses if n in c]
            if not own:
                continue
            mine = set().union(*(content_tokens(" ".join(c)) for c in own))
            others = [content_tokens(" ".join(c))
                      for c in clauses if n not in c and any(t.isdigit() for t in c)]
            for w in words:
                if w not in mine and any(w in ctoks for ctoks in others):
                    return w, n
    return None


def judge_support(proposition: str, paragraph: str) -> SupportJudgment:
    """Lexical support of ``proposition`` by ``paragraph``, by fixed rules:

    1. under PARTIAL_COVERAGE of the proposition's content words in the
       paragraph: DOES_NOT_SUPPORT (the paragraph is about something else);
    2. negation in one of proposition / best-matching sentence but not the
       other: DOES_NOT_SUPPORT (the paragraph says the opposite);
    3. scope-restricting qualifier in the proposition absent from the
       paragraph ("only", "solely", etc.): PARTIAL;
    4. absolute negator in the proposition ("never", "always") weakened by
       a conditional in the best-matching sentence ("if", "however"): PARTIAL;
    5. a number of the proposition that the paragraph also has, whose
       neighbouring proposition word sits in another number's clause of the
       paragraph sentence instead of its own (``_misbound_number``): PARTIAL;
    6. a number/section reference in the best-matching sentence conjoined
       with another number that the proposition drops: PARTIAL;
    7. under SUPPORTS_COVERAGE, or a number in the proposition missing from
       the paragraph: PARTIAL;
    8. otherwise SUPPORTS.

    Rule 2 also looks past the best-matching sentence when the proposition
    is not negated: another sentence of the paragraph that holds a
    proposition word the best sentence lacks, and is negated, also gives
    DOES_NOT_SUPPORT (``_negated_elsewhere``).
    """
    prop = content_tokens(proposition)
    para = content_tokens(paragraph)
    found = prop & para
    coverage = len(found) / len(prop) if prop else 0.0
    missing = tuple(sorted(prop - para))
    sents = _sentences(paragraph) or [paragraph]
    best = max(sents, key=lambda s: (len(prop & content_tokens(s)), -len(s)))
    pct = f"{coverage:.0%} of the proposition's content words are in the paragraph"
    numbers = sorted(t for t in prop if t.isdigit() and t not in para)

    if coverage < PARTIAL_COVERAGE:
        return SupportJudgment(Support.DOES_NOT_SUPPORT, coverage, missing, best,
                               f"only {pct}")
    if _negated(proposition) != _negated(best):
        side = "paragraph" if _negated(best) else "proposition"
        return SupportJudgment(Support.DOES_NOT_SUPPORT, coverage, missing, best,
                               f"{pct}, but only the {side} is negated in the best-matching sentence")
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
        word, n = misbound
        return SupportJudgment(Support.PARTIAL, coverage, missing, best,
                               f"{pct}; in the paragraph '{word}' sits in another number's clause, "
                               f"not in the clause of {n}")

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
