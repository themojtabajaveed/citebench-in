"""Loader for the CiteBench-IN CSV splits.

Splits (label guide: the court-documented set and the synthetic set never mix):

    court_documented  citebench-in_seed_fake_court_documented.csv
    real_candidate    citebench-in_seed100_real_candidates.csv (SC 2024)
                      citebench-in_seed50_{bombay,delhi}_hc_real_candidates.csv
    synthetic         citebench-in_synthetic_fakes_v0.1.csv
                      citebench-in_perturbation_batch*_v0.1.csv

Every item gets a ``text``: the citation as a checker would receive it. HC
orders have no reporter citation, so their text is "<parties>, <CNR>".

Label provenance (``label_status``): human_label wins when filled
("human"); otherwise court-documented items are "court", synthetic items are
"constructed", and real candidates are "prelabel" (REAL_OK because they
were sampled from official metadata; not yet adjudicated). A compound court
label such as "FAKE_INVENTED + UNSUPPORTED (mixed, ...)" loads as UNVERIFIABLE
(label guide: ambiguity -> UNVERIFIABLE); ``raw_label`` keeps the original.

Label strength (``label_strength``, CSV column of the same name): "weak"
marks a synthetic FAKE_INVENTED item whose citation is in a reporter the
reference corpus does not index (SCC, SCC OnLine, AIR; the SC and HC metadata
key on SCR, INSC and CNR only). Nothing there can show that the citation does
not exist or belongs to another judgment, so the label rests on construction
alone. Every other item, and every file without the column, is "standard".
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Iterator, Mapping

from .labeller import Label
from .parser import ParsedCitation, parse_citation

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent


class Split(str, Enum):
    COURT_DOCUMENTED = "court_documented"
    REAL_CANDIDATE = "real_candidate"
    SYNTHETIC = "synthetic"


SPLIT_FILES: dict[Split, tuple[str, ...]] = {
    Split.COURT_DOCUMENTED: ("citebench-in_seed_fake_court_documented.csv",),
    Split.REAL_CANDIDATE: (
        "citebench-in_seed100_real_candidates.csv",
        "citebench-in_seed50_bombay_hc_real_candidates.csv",
        "citebench-in_seed50_delhi_hc_real_candidates.csv",
    ),
    Split.SYNTHETIC: (
        "citebench-in_synthetic_fakes_v0.1.csv",
        "citebench-in_perturbation_batch*_v0.1.csv",
    ),
}

# CSVs in the data dir that are deliberately not benchmark items.
NON_ITEM_FILES = ("citebench-in_lookup_evidence_v0.1.csv",)

WEAK, STANDARD = "weak", "standard"
LABEL_STRENGTHS = (WEAK, STANDARD)
# Reporters the SC/HC metadata corpus does not index: an invented citation in
# one of these cannot be disproved from the corpus (see module docstring).
UNINDEXED_REPORTERS = ("SCC", "SCC OnLine", "AIR")

_HC_CASE_PREFIX = re.compile(r"^.*?/\d{4}\s+of\s+")
_CITED_PARA_NOTE = re.compile(r"cited paragraph (\d+)")


@dataclass(frozen=True)
class Item:
    item_id: str
    split: Split
    source_file: str
    text: str
    label: Label
    label_status: str
    raw_label: str = ""          # label exactly as written in the CSV
    perturbation: str | None = None
    base_item: str | None = None
    cited_para: int | None = None
    actual_max_para: int | None = None
    cnr: str | None = None
    label_strength: str = STANDARD
    row: Mapping[str, str] = field(default_factory=dict, compare=False, repr=False)

    def parse(self) -> ParsedCitation:
        return parse_citation(self.text)


def _opt(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _opt_int(v: str | None) -> int | None:
    v = _opt(v)
    return int(float(v)) if v is not None else None


def _label(value: str, where: str) -> Label:
    """One label from the guide. A compound of valid labels ("A + B (mixed)")
    is ambiguous, so it becomes UNVERIFIABLE; anything else unknown raises."""
    value = value.strip()
    try:
        return Label(value)
    except ValueError:
        parts = re.findall(r"\b[A-Z][A-Z_]+[A-Z]\b", value)
        if len(parts) >= 2 and all(p in Label.__members__ for p in parts):
            return Label.UNVERIFIABLE
        raise ValueError(f"{where}: unknown label {value!r}") from None


def _join(*parts: str | None) -> str:
    return ", ".join(p.strip() for p in parts if p and p.strip())


def _item(split: Split, fname: str, row: dict[str, str]) -> Item:
    iid = row["item_id"].strip()
    where = f"{fname}:{iid}"
    cnr = _opt(row.get("cnr"))

    if split is Split.REAL_CANDIDATE:
        if "title" in row:  # SC seed: title + SCR citation
            text = _join(row["title"], row["citation"])
        else:               # HC seed: parties minus the case-number prefix, + CNR
            text = _join(_HC_CASE_PREFIX.sub("", row["parties"]), cnr)
        label, status, raw = Label.REAL_OK, "prelabel", row.get("prelabel", "")
    elif split is Split.COURT_DOCUMENTED:
        text = row["citation_as_cited"].strip()
        raw = row["label"]
        label, status = _label(raw, where), "court"
    else:
        text = _join(row.get("case_name_as_cited"), row["citation_as_cited"])
        raw = row.get("label") or row.get("true_label") or ""
        label, status = _label(raw, where), "constructed"

    if _opt(row.get("human_label")):
        raw = row["human_label"]
        label, status = _label(raw, where), "human"

    strength = _opt(row.get("label_strength")) or STANDARD
    if strength not in LABEL_STRENGTHS:
        raise ValueError(f"{where}: unknown label_strength {strength!r}")

    cited_para = parse_citation(text).paragraph
    if cited_para is None:  # synthetic v0.1 keeps the cited para in the mutation note
        m = _CITED_PARA_NOTE.search(row.get("mutation", ""))
        cited_para = int(m.group(1)) if m else None

    return Item(
        item_id=iid,
        split=split,
        source_file=fname,
        text=text,
        label=label,
        label_status=status,
        raw_label=raw.strip(),
        perturbation=_opt(row.get("perturbation_type")) or _opt(row.get("mutation")),
        base_item=_opt(row.get("base_item")),
        cited_para=cited_para,
        actual_max_para=_opt_int(row.get("actual_max_para")),
        cnr=cnr,
        label_strength=strength,
        row=MappingProxyType(dict(row)),
    )


def split_paths(split: Split, data_dir: Path | str = DEFAULT_DATA_DIR) -> list[Path]:
    data_dir = Path(data_dir)
    paths: list[Path] = []
    for pattern in SPLIT_FILES[split]:
        found = sorted(data_dir.glob(pattern))
        if not found:
            raise FileNotFoundError(f"no file matches {pattern!r} in {data_dir}")
        paths.extend(found)
    return paths


def load_split(split: Split | str, data_dir: Path | str = DEFAULT_DATA_DIR) -> Iterator[Item]:
    split = Split(split)
    for path in split_paths(split, data_dir):
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                yield _item(split, path.name, row)


def load_all(data_dir: Path | str = DEFAULT_DATA_DIR) -> Iterator[Item]:
    for split in Split:
        yield from load_split(split, data_dir)
