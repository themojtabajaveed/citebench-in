"""Citation parser for Indian case citations (label pipeline stage 1: Parse).

Accepted forms (label guide v0.1 + label pipeline v0.1):

    SCC          (2015) 2 SCC 1      2008 5 SCC 230      (2010) 3 SCC (Cri) 81
    SCC OnLine   2020 SCC OnLine SC 341      2023 SCC OnLine Del 1234
    AIR          AIR 2025 SC 3312    AIR 1990 Del 123
    SCR          [2024] 3 S.C.R. 417     [1967] 1 SCR 934    [1950] SCR 88
    INSC         2024 INSC 209                      (SC neutral citation)
    HC neutral   2024:BHC-AUG:15251-DB    2024:DHC:1234 (HC neutral citation)
    CNR          ESCR010001482024    DLHC010710452024  (eCourts case number)

For SCC OnLine, INSC and HC neutral forms the serial number is stored in
``page``: it plays the page's role in the lookup key. A pinpoint paragraph
("para 20", "paras 12-14", "¶ 7") after the reporter is captured too.

Pure standard library, no network.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

REPORTERS = ("SCC", "SCC OnLine", "AIR", "SCR", "INSC", "HC_NEUTRAL", "CNR")

# Order matters only for ties at the same start position: more specific first.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SCC OnLine", re.compile(
        r"(?P<year>\d{4})\s+SCC\s*On[Ll]ine\s+(?P<court>[A-Z][A-Za-z&]*)\s+(?P<page>\d+)")),
    ("SCC", re.compile(
        r"[(\[]?(?P<year>\d{4})[)\]]?\s+(?P<volume>\d+)\s+SCC"
        r"(?:\s*\((?P<series>Cri|Civ|L&S|Tax)\))?\s+(?P<page>\d+)")),
    ("SCR", re.compile(
        r"[\[(](?P<year>\d{4})[\])]\s+(?:(?P<volume>\d+)\s+)?S\.?\s?C\.?\s?R\.?\s+(?P<page>\d+)")),
    ("AIR", re.compile(
        r"\bAIR\s+(?P<year>\d{4})\s+(?P<court>[A-Z][A-Za-z&]*)\s+(?P<page>\d+)")),
    ("INSC", re.compile(r"\b(?P<year>\d{4})\s+INSC\s+(?P<page>\d+)")),
    ("HC_NEUTRAL", re.compile(
        r"\b(?P<year>\d{4}):(?P<court>[A-Z]+(?:-[A-Z]+)?):(?P<page>\d+)(?:-(?P<bench>DB|FB))?\b")),
    ("CNR", re.compile(r"\b(?P<cnr>(?P<court>[A-Z]{4})\d{8}(?P<year>\d{4}))\b")),
)

_PARA = re.compile(
    r"(?:\bparas?\b|\bparagraphs?\b|¶+)\.?\s*(?P<para>\d+)"
    r"(?:\s*(?:-|–|to|and|&)\s*(?P<para_end>\d+))?",
    re.IGNORECASE,
)

# Lower-case "v." only: a capital "V." is far more often an initial (V.S. Dempo).
_VERSUS = re.compile(r"\s+(?:v\.|v/s\.?|vs\.?|Vs\.?|VS\.?|versus|Versus|VERSUS)(?:\s+|$)")
_QUOTED_NAME = re.compile(r'^"(?P<name>[^"]+)"\s*(?:\([^)]*\))?$')
_PLACEHOLDER = {"", "...", "…"}


@dataclass(frozen=True)
class ParsedCitation:
    raw: str
    case_name: str | None = None
    petitioner: str | None = None
    respondent: str | None = None
    reporter: str | None = None      # one of REPORTERS, or None if no citation found
    year: int | None = None
    volume: int | None = None
    court: str | None = None         # SCC OnLine / AIR court code, HC-neutral court, CNR prefix
    page: int | None = None          # page, or serial number for OnLine / neutral forms
    series: str | None = None        # SCC (Cri), SCC (L&S), ...
    cnr: str | None = None           # full 16-character CNR when reporter == "CNR"
    paragraph: int | None = None
    paragraph_end: int | None = None

    @property
    def has_citation(self) -> bool:
        return self.reporter is not None

    @property
    def key(self) -> tuple | None:
        """Lookup key: same judgment-in-the-same-reporter compares equal."""
        if self.reporter is None:
            return None
        if self.reporter == "CNR":
            return ("CNR", self.cnr)
        return (self.reporter, self.year, self.volume, self.court, self.series, self.page)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _int(v: str | None) -> int | None:
    return int(v) if v is not None else None


def _split_parties(name: str) -> tuple[str | None, str | None]:
    parts = _VERSUS.split(name, maxsplit=1)
    pet = parts[0].strip(" ,") or None
    resp = parts[1].strip(" ,") if len(parts) > 1 else None
    if resp in _PLACEHOLDER:
        resp = None
    return pet, resp


def _first_reporter(text: str):
    best = None
    for priority, (reporter, pat) in enumerate(_PATTERNS):
        m = pat.search(text)
        if m and (best is None or (m.start(), priority) < (best[1].start(), best[2])):
            best = (reporter, m, priority)
    return best


def parse_citation(text: str) -> ParsedCitation:
    """Parse one citation string. Never raises; unparseable parts come back None."""
    raw = text
    text = _clean(text or "")
    hit = _first_reporter(text)

    fields: dict = {}
    if hit:
        reporter, m, _ = hit
        g = m.groupdict()
        fields = dict(
            reporter=reporter,
            year=_int(g.get("year")),
            volume=_int(g.get("volume")),
            court=g.get("court"),
            page=_int(g.get("page")),
            series=g.get("series"),
            cnr=g.get("cnr"),
        )
        name_part, tail = text[: m.start()], text[m.end():]
    else:
        name_part, tail = text, ""

    para = _PARA.search(tail if hit else text)
    if para:
        fields["paragraph"] = int(para.group("para"))
        fields["paragraph_end"] = _int(para.group("para_end"))
        if not hit:
            name_part = text[: para.start()]

    name = _clean(name_part).strip(" ,:;")
    q = _QUOTED_NAME.match(name)
    if q:
        name = q.group("name").strip()
    case_name = name or None
    pet, resp = _split_parties(name) if case_name else (None, None)

    return ParsedCitation(raw=raw, case_name=case_name, petitioner=pet, respondent=resp, **fields)
