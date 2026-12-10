"""Which court a citation belongs to, and which courts an index covers.

The resolver's "two independent lookups" rule counts the indexes it searched.
A miss in an index that could never hold the judgment is not evidence that the
judgment was invented: with the Delhi index dropped, a real Delhi High Court
order misses the SC and Bombay indexes and would read FAKE_INVENTED. This
module lets the resolver ask, before calling a miss a failed lookup, whether
any loaded index covers the cited court at all (``Resolver.resolve``, step 3).

Canonical court names: ``SC``, ``HC-Delhi``, ``HC-Bombay``.

``court_of(parsed)`` reads the court off the parsed citation:

    SCC, SCR, INSC                   SC (Supreme Court-only reporters)
    SCC OnLine / AIR court code      SC -> SC, Del/Delhi -> HC-Delhi, Bom/Bombay -> HC-Bombay
    HC neutral court code            DHC -> HC-Delhi, BHC, BHC-* -> HC-Bombay
    CNR establishment prefix         ESCR -> SC, DLHC -> HC-Delhi, HCBM -> HC-Bombay
    no citation (case name only)     None: the court is unknown, the guard does not apply

A recognised reporter whose court code is not in these tables gives
``unmapped:<reporter>:<code>``, a court no index covers, so a miss there is
UNVERIFIABLE rather than FAKE_INVENTED.

``court_of_label(label)`` maps an index record's free-text ``court`` field
("SC", "Delhi HC", "HC-Delhi", "Bombay High Court", ...) to a canonical name,
or None when the label is not recognised.

Pure standard library, no network.
"""
from __future__ import annotations

import re

from .parser import ParsedCitation

SC, HC_DELHI, HC_BOMBAY = "SC", "HC-Delhi", "HC-Bombay"
COURTS = frozenset({SC, HC_DELHI, HC_BOMBAY})
UNMAPPED_PREFIX = "unmapped:"

_SC_ONLY_REPORTERS = frozenset({"SCC", "SCR", "INSC"})
_REPORTER_COURT_CODES = {          # SCC OnLine and AIR court codes
    "SC": SC,
    "Del": HC_DELHI, "Delhi": HC_DELHI,
    "Bom": HC_BOMBAY, "Bombay": HC_BOMBAY,
}
_CNR_PREFIXES = {"ESCR": SC, "DLHC": HC_DELHI, "HCBM": HC_BOMBAY}

_LABELS = {
    SC: ("sc", "supreme court", "supreme court of india"),
    HC_DELHI: ("delhi hc", "hc delhi", "delhi high court", "high court of delhi"),
    HC_BOMBAY: ("bombay hc", "hc bombay", "bombay high court", "high court of bombay"),
}
_LABEL_TO_COURT = {lab: court for court, labs in _LABELS.items() for lab in labs}


def _neutral_court(code: str) -> str | None:
    if code == "DHC":
        return HC_DELHI
    if code == "BHC" or code.startswith("BHC-"):
        return HC_BOMBAY
    return None


def court_of(parsed: ParsedCitation) -> str | None:
    """Canonical court of the cited judgment; None when the text carries no citation."""
    rep = parsed.reporter
    if rep is None:
        return None
    if rep in _SC_ONLY_REPORTERS:
        return SC
    code = parsed.court or ""
    if rep in ("SCC OnLine", "AIR"):
        court = _REPORTER_COURT_CODES.get(code)
    elif rep == "HC_NEUTRAL":
        court = _neutral_court(code)
    elif rep == "CNR":
        code = (parsed.cnr or "")[:4]
        court = _CNR_PREFIXES.get(code)
    else:
        court = None
    return court or f"{UNMAPPED_PREFIX}{rep}:{code or '?'}"


def court_of_label(label: str | None) -> str | None:
    """Canonical court for an index record's ``court`` field, or None if unrecognised."""
    norm = re.sub(r"[\s_\-.]+", " ", (label or "").strip().lower()).strip()
    return _LABEL_TO_COURT.get(norm)
