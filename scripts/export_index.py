"""Export corpus metadata files to a resolver index (JSONL, see citebench/resolver.py).

Input forms, chosen by file extension:

    .parquet  Supreme Court metadata: columns title, citation, case_id, cnr,
              decision_date, and path when present (the judgment PDF on
              the S3 mirror, read by the RAG stage); others are ignored.
              Lookup keys: citation, case_id (INSC neutral citation), cnr.
    .csv      High Court metadata: columns parties, case_number, cnr,
              decision_date (others ignored). No reporter citation. title is
              the parties string, case_number goes to case_id. Lookup keys:
              cnr and case_number, but only keys the citation parser reads
              become exact keys, and it has no case-number form, so in
              practice HC records are found by CNR or by BM25 on the title.

Every record is stamped with ``--court``. Rows without a title are skipped
and counted. All input files go to one output index: give each corpus its
own index, because the resolver counts one lookup per index.

    python -m scripts.export_index --court SC -o sc.jsonl sc_2023.parquet sc_2024.parquet
    python -m scripts.export_index --court HC-Delhi -o hc_delhi.jsonl delhi_2024.csv

Standard library only, except pandas + pyarrow for parquet input, imported
only when a parquet file is read. No network.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Iterator

from citebench.parser import parse_citation

SC_COLUMNS = ("title", "citation", "case_id", "cnr", "decision_date")
SC_OPTIONAL = ("path",)  # judgment PDF path on the S3 mirror (citebench.rag)
HC_COLUMNS = ("parties", "case_number", "cnr", "decision_date")
# Source column -> index field, per form. Order is the order keys are reported.
SC_KEYS = {"citation": "citation", "case_id": "case_id", "cnr": "cnr"}
HC_KEYS = {"cnr": "cnr", "case_number": "case_id"}

_DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%d/%m/%Y")


@dataclass
class FileSummary:
    path: Path
    rows: int = 0
    written: int = 0
    skipped: int = 0                                         # no title
    present: dict[str, int] = field(default_factory=dict)    # key column non-empty
    keyed: dict[str, int] = field(default_factory=dict)      # ... and parses to a lookup key

    def lines(self) -> list[str]:
        out = [f"{self.path.name}: {self.rows} rows, {self.written} written, "
               f"{self.skipped} skipped (no title)"]
        for col in self.present:
            out.append(f"  key {col}: {self.keyed[col]} indexed "
                       f"(of {self.present[col]} non-empty)")
        return out


def _str(v: object) -> str | None:
    """Non-empty stripped string, or None for None / NaN / NaT / ''."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if type(v).__name__ in ("NaTType", "NAType"):
        return None
    s = str(v).strip()
    return s or None


def _date(v: object) -> str | None:
    """ISO date (YYYY-MM-DD) when recognisable, else the value as given."""
    if isinstance(v, (datetime, date)):  # also pandas.Timestamp
        return v.strftime("%Y-%m-%d")
    s = _str(v)
    if s is None:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return s


def _check_columns(path: Path, have: Iterable[str], need: tuple[str, ...]) -> None:
    missing = [c for c in need if c not in set(have)]
    if missing:
        raise ValueError(f"{path}: missing column(s) {', '.join(missing)}")


def _read_parquet(path: Path) -> Iterator[dict]:
    try:
        import pandas as pd
        import pyarrow.parquet as pq
    except ImportError as e:
        raise RuntimeError(f"{path}: parquet input needs pandas and pyarrow "
                           f"(python -m pip install pandas pyarrow): {e}") from None
    names = pq.read_schema(path).names
    _check_columns(path, names, SC_COLUMNS)
    cols = [*SC_COLUMNS, *(c for c in SC_OPTIONAL if c in names)]
    df = pd.read_parquet(path, columns=cols)
    for row in df.astype(object).itertuples(index=False):
        yield dict(zip(cols, row))


def _read_csv(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        _check_columns(path, reader.fieldnames or (), HC_COLUMNS)
        yield from reader


def _sc_record(row: dict, court: str) -> dict:
    return {"citation": _str(row["citation"]), "title": _str(row["title"]),
            "case_id": _str(row["case_id"]), "cnr": _str(row["cnr"]),
            "decision_date": _date(row["decision_date"]), "court": court,
            "path": _str(row.get("path"))}


def _hc_record(row: dict, court: str) -> dict:
    return {"citation": None, "title": _str(row["parties"]),
            "case_id": _str(row["case_number"]), "cnr": _str(row["cnr"]),
            "decision_date": _date(row["decision_date"]), "court": court}


FORMS = {".parquet": (_read_parquet, _sc_record, SC_KEYS),
         ".csv": (_read_csv, _hc_record, HC_KEYS)}


def export(inputs: Iterable[Path | str], court: str, out: Path | str) -> list[FileSummary]:
    """Write every input's records to ``out``; one summary per input file."""
    court = court.strip()
    if not court:
        raise ValueError("--court must be non-empty")
    paths = [Path(p) for p in inputs]
    for p in paths:
        if p.suffix.lower() not in FORMS:
            raise ValueError(f"{p}: expected a .parquet (SC) or .csv (HC) file")
    out = Path(out)
    tmp = out.with_name(out.name + ".tmp")  # no half-written index on error
    summaries = []
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            for p in paths:
                summaries.append(_export_file(p, court, fh))
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return summaries


def _export_file(path: Path, court: str, fh) -> FileSummary:
    read, make, keys = FORMS[path.suffix.lower()]
    s = FileSummary(path, present=dict.fromkeys(keys, 0), keyed=dict.fromkeys(keys, 0))
    for row in read(path):
        s.rows += 1
        rec = make(row, court)
        if rec["title"] is None:  # the index format requires a title
            s.skipped += 1
            continue
        for col, fld in keys.items():
            if rec[fld]:
                s.present[col] += 1
                s.keyed[col] += parse_citation(rec[fld]).key is not None
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        s.written += 1
    return s


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("inputs", nargs="+", help=".parquet (SC form) or .csv (HC form) metadata files")
    ap.add_argument("--court", required=True, help="court label stamped on every record, e.g. SC, HC-Delhi")
    ap.add_argument("-o", "--out", required=True, help="output JSONL index")
    args = ap.parse_args(list(argv) if argv is not None else None)
    try:
        summaries = export(args.inputs, args.court, args.out)
    except (OSError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    total = sum(s.written for s in summaries)
    print(f"wrote {total} records to {args.out} (court {args.court.strip()})")
    for s in summaries:
        print("\n".join("  " + line for line in s.lines()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
