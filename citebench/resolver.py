"""Resolver (label pipeline stage 2: Resolve) over local metadata indexes.

Index format (JSONL, UTF-8, one JSON object per line; blank lines skipped):

    {"citation": "[2024] 3 S.C.R. 417",
     "title": "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA AND OTHERS",
     "case_id": "2024 INSC 209",
     "cnr": "ESCR010001482024",
     "decision_date": "2024-03-15",
     "court": "SC",
     "path": "2024_3_417_420"}

``title`` is required (a non-empty string). The other six keys may be
missing, null or "". Unknown keys are ignored. ``path`` is the SC metadata
path of the judgment PDF; only the RAG stage (``citebench.rag``) reads it.
``citation``, ``case_id`` and ``cnr`` are each run through ``parse_citation``;
any that parse become exact lookup keys for the record. ``title`` is the only BM25 text.

Resolution, per ``Resolver.resolve``:

1. Citation pass: the parsed citation's ``key`` is looked up exactly in
   every index. A hit is a match; name agreement is then judged against the
   record's title (a disagreement is how FAKE_WRONG_CASE shows up).
2. Name pass (only if step 1 finds nothing): BM25 over titles with the
   case name as the query, then the top ``top_k`` hits are checked for
   name agreement. If one agrees and the text carries no citation, that is
   a match. If one agrees but the citation was not found, the result is
   ambiguous: the case exists, but the cited reporter string is unconfirmed.
3. Otherwise every index consulted counts as one failed lookup. Give the
   resolver separate indexes for separate corpora (for example SC and HC
   metadata) so that "two independent lookups" means what it says.
   Court guard: when the citation names a court (``citebench.courts.court_of``)
   and no loaded index covers that court, the miss is not a failed lookup at
   all: no index could have held the judgment. The result carries
   ``uncovered_court``, ``failed_lookups`` is 0 and the labeller answers
   UNVERIFIABLE. A citation that names no court (case name only) is counted as
   before.

An index covers the courts it is told to (``courts=``) or, by default, the
courts its records' ``court`` field names (``citebench.courts.court_of_label``);
an index whose labels name no known court covers none.

BM25 is ported from ``citebench-in_bm25_baseline.py`` (k1=1.5, b=0.75,
idf = ln((N - df + 0.5) / (df + 0.5) + 1), tokens = [a-z0-9]+, query tokens
counted with repetition). It uses an inverted index instead of scoring every
document, which gives the same scores.

``MetadataIndex.from_jsonl`` streams the file once and keeps only postings,
document lengths, exact keys and the byte offset of each line. A record is
re-read from disk when it is returned, so a 50k+ record export never sits in
memory as Python objects.

Pure standard library, no network.
"""
from __future__ import annotations

import json
import math
import re
from array import array
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator

from .courts import COURTS, court_of, court_of_label
from .labeller import Resolution, Support
from .parser import ParsedCitation, parse_citation

K1, B = 1.5, 0.75
INDEX_FIELDS = ("citation", "title", "case_id", "cnr", "decision_date", "court", "path")
KEY_FIELDS = ("citation", "case_id", "cnr")

# Name agreement: the share of a party's content tokens found in the title,
# taken for the weaker side. >= AGREE agrees, <= DISAGREE disagrees, and
# anything between is left undecided (None), which the labeller turns into
# UNVERIFIABLE.
AGREE, DISAGREE = 0.6, 0.25
_NAME_STOP = frozenset(
    "the of and anr ors another others ltd limited pvt private m s v vs versus co etc in re"
    .split())


def tok(s: str | None) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(s or "").lower())


@dataclass(frozen=True)
class IndexRecord:
    title: str
    citation: str | None = None
    case_id: str | None = None
    cnr: str | None = None
    decision_date: str | None = None
    court: str | None = None
    path: str | None = None          # SC metadata path of the judgment PDF (citebench.rag)

    @classmethod
    def from_json(cls, obj: object, where: str = "") -> "IndexRecord":
        if not isinstance(obj, dict):
            raise ValueError(f"{where}: expected a JSON object")
        title = obj.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{where}: 'title' must be a non-empty string")
        vals = {}
        for f in INDEX_FIELDS:
            if f != "title":
                v = obj.get(f)
                vals[f] = (str(v).strip() or None) if v is not None else None
        return cls(title=title.strip(), **vals)

    def keys(self) -> set[tuple]:
        keys = set()
        for f in KEY_FIELDS:
            v = getattr(self, f)
            k = parse_citation(v).key if v else None
            if k is not None:
                keys.add(k)
        return keys


def iter_index(path: Path | str) -> Iterator[tuple[int, IndexRecord]]:
    """Stream (byte offset, record) pairs from a JSONL index file."""
    path = Path(path)
    with path.open("rb") as fh:
        lineno = 0
        while True:
            offset = fh.tell()
            line = fh.readline()
            if not line:
                return
            lineno += 1
            if not line.strip():
                continue
            where = f"{path.name}:{lineno}"
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{where}: invalid JSON ({e.msg})") from None
            yield offset, IndexRecord.from_json(obj, where)


class MetadataIndex:
    """BM25 over titles plus exact citation keys, for one corpus."""

    def __init__(self, name: str = "index", courts: Iterable[str] | None = None):
        self.name = name
        self._court_labels: set[str] = set()
        self._declared_courts: frozenset[str] | None = None
        if courts is not None:
            declared = frozenset(courts)
            unknown = sorted(declared - COURTS)
            if unknown:
                raise ValueError(f"unknown court(s) {unknown}; expected some of {sorted(COURTS)}")
            self._declared_courts = declared
        self._postings: dict[str, tuple[array, array]] = defaultdict(
            lambda: (array("I"), array("I")))
        self._lens = array("I")
        self._total_len = 0
        self._keys: dict[tuple, list[int]] = defaultdict(list)
        self._fetch: Callable[[int], IndexRecord] | None = None

    # --- building ---------------------------------------------------------------
    def _add(self, rec: IndexRecord) -> int:
        i = len(self._lens)
        toks = tok(rec.title)
        self._lens.append(len(toks))
        self._total_len += len(toks)
        for t, f in Counter(toks).items():
            docs, tfs = self._postings[t]
            docs.append(i)
            tfs.append(f)
        for k in rec.keys():
            self._keys[k].append(i)
        if rec.court:
            self._court_labels.add(rec.court)
        return i

    @classmethod
    def from_records(cls, records: Iterable[IndexRecord], name: str = "index",
                     courts: Iterable[str] | None = None) -> "MetadataIndex":
        """In-memory index (small sets, tests)."""
        idx = cls(name, courts)
        store: list[IndexRecord] = []
        for r in records:
            idx._add(r)
            store.append(r)
        idx._fetch = store.__getitem__
        return idx

    @classmethod
    def from_jsonl(cls, path: Path | str, name: str | None = None,
                   courts: Iterable[str] | None = None) -> "MetadataIndex":
        """Streaming build: records stay on disk and are re-read by offset."""
        path = Path(path)
        idx = cls(name or path.stem, courts)
        offsets = array("Q")
        for off, rec in iter_index(path):
            idx._add(rec)
            offsets.append(off)

        def fetch(i: int) -> IndexRecord:
            with path.open("rb") as fh:
                fh.seek(offsets[i])
                return IndexRecord.from_json(json.loads(fh.readline()), f"{path.name}@{offsets[i]}")
        idx._fetch = fetch
        return idx

    # --- querying ---------------------------------------------------------------
    def __len__(self) -> int:
        return len(self._lens)

    @property
    def court_labels(self) -> frozenset[str]:
        """The distinct ``court`` values of the records, as written."""
        return frozenset(self._court_labels)

    @property
    def courts(self) -> frozenset[str]:
        """Canonical courts this index covers: the declared ones, else those its
        records' ``court`` labels name. Unrecognised labels cover nothing."""
        if self._declared_courts is not None:
            return self._declared_courts
        return frozenset(c for c in map(court_of_label, self._court_labels) if c)

    def record(self, i: int) -> IndexRecord:
        if self._fetch is None:
            raise IndexError(i)
        return self._fetch(i)

    def by_key(self, key: tuple | None) -> list[int]:
        return list(self._keys.get(key, ())) if key is not None else []

    def scores(self, query: str) -> dict[int, float]:
        """BM25 score of every document sharing a token with the query."""
        n = len(self._lens)
        if not n:
            return {}
        avgdl = self._total_len / n
        out: dict[int, float] = defaultdict(float)
        for t in tok(query):
            if t not in self._postings:
                continue
            docs, tfs = self._postings[t]
            idf = math.log((n - len(docs) + 0.5) / (len(docs) + 0.5) + 1)
            for i, f in zip(docs, tfs):
                out[i] += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * self._lens[i] / avgdl))
        return dict(out)

    def search(self, query: str, k: int = 10) -> list[tuple[int, float]]:
        """Top-k (doc, score), best first; ties keep index order, as the baseline."""
        s = self.scores(query)
        return sorted(s.items(), key=lambda x: (-x[1], x[0]))[:k]


def name_agreement(parsed: ParsedCitation, title: str) -> float | None:
    """Share of the cited parties' content tokens present in ``title`` (weaker side)."""
    sides = [parsed.petitioner, parsed.respondent] if parsed.petitioner else [parsed.case_name]
    title_toks = set(tok(title))
    fracs = []
    for side in sides:
        toks = {t for t in tok(side) if t not in _NAME_STOP}
        if toks:
            fracs.append(len(toks & title_toks) / len(toks))
    return min(fracs) if fracs else None


def _agrees(a: float | None) -> bool | None:
    if a is None:
        return None
    if a >= AGREE:
        return True
    if a <= DISAGREE:
        return False
    return None


@dataclass(frozen=True)
class ResolveResult:
    parsed: ParsedCitation
    record: IndexRecord | None          # best-matching record, None on a miss
    score: float = 0.0                  # BM25 score of record for the case name
    matched_by: str | None = None       # "citation" | "name" | None
    index: str | None = None            # name of the index that matched
    name_agreement: float | None = None
    name_agrees: bool | None = None
    lookups: int = 0                    # indexes consulted
    ambiguous: bool = False
    note: str = ""
    candidates: tuple[tuple[IndexRecord, float], ...] = ()  # BM25 top hits, for inspection
    uncovered_court: str | None = None  # miss on a court that no index covers

    @property
    def matched(self) -> bool:
        return self.record is not None

    @property
    def failed_lookups(self) -> int:
        """Lookups that could have found the judgment and did not."""
        if self.record is not None or self.uncovered_court:
            return 0
        return self.lookups

    def to_resolution(self, para_exists: bool | None = None, proposition_given: bool = False,
                      support: Support | None = None) -> Resolution:
        """Hand-off to the labeller. The index holds no paragraph data, so a
        cited paragraph stays unchecked unless ``para_exists`` is supplied."""
        return Resolution(
            matched=self.record is not None,
            failed_lookups=self.failed_lookups,
            name_agrees=self.name_agrees,
            cited_para=self.parsed.paragraph,
            para_exists=para_exists,
            proposition_given=proposition_given,
            support=support,
            ambiguous=self.ambiguous,
            note=self.note,
            uncovered_court=None if self.record is not None else self.uncovered_court,
        )


class Resolver:
    def __init__(self, *indexes: MetadataIndex, top_k: int = 10):
        if not indexes:
            raise ValueError("Resolver needs at least one index")
        self.indexes = indexes
        self.top_k = top_k

    def resolve(self, parsed: ParsedCitation) -> ResolveResult:
        n = len(self.indexes)
        query = parsed.case_name or ""

        # 1. Citation pass: exact key, every index.
        for idx in self.indexes:
            hits = idx.by_key(parsed.key)
            if not hits:
                continue
            scores = idx.scores(query)
            ranked = sorted(hits, key=lambda i: (-scores.get(i, 0.0), i))
            best = ranked[0]
            rec = idx.record(best)
            a = name_agreement(parsed, rec.title)
            collision = len(ranked) > 1
            return ResolveResult(
                parsed, rec, scores.get(best, 0.0), "citation", idx.name, a, _agrees(a), n,
                ambiguous=collision,
                note=f"{len(ranked)} records share citation key {parsed.key}" if collision else "")

        # 2. Name pass: BM25 top-k, first candidate whose name agrees.
        cands: list[tuple[IndexRecord, float]] = []
        for idx in self.indexes:
            for i, s in idx.search(query, self.top_k) if query else ():
                rec = idx.record(i)
                cands.append((rec, s))
                a = name_agreement(parsed, rec.title)
                if _agrees(a):
                    unconfirmed = parsed.has_citation
                    return ResolveResult(
                        parsed, rec, s, "name", idx.name, a, True, n,
                        ambiguous=unconfirmed,
                        note=("case found by name, but cited citation "
                              f"{parsed.key} is not in any index") if unconfirmed else "",
                        candidates=tuple(cands))

        # 3. Miss. If the citation names a court that no loaded index covers,
        # none of the lookups could have found it: not a failed lookup.
        cands.sort(key=lambda c: -c[1])
        court = court_of(parsed)
        uncovered = (court if court is not None
                     and not any(court in idx.courts for idx in self.indexes) else None)
        note = f"no match in {n} index(es)"
        if uncovered:
            note += f"; none of them covers court {uncovered}"
        return ResolveResult(parsed, None, lookups=n, note=note,
                             candidates=tuple(cands[: self.top_k]),
                             uncovered_court=uncovered)

    def resolve_text(self, text: str) -> ResolveResult:
        return self.resolve(parse_citation(text))
