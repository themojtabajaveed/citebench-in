"""Index export tests: tiny SC parquet / HC CSV inputs -> JSONL index -> resolver (no network)."""
import csv
import json
import sys

import pytest

from citebench.labeller import Label, RuleLabeller
from citebench.parser import parse_citation
from citebench.resolver import MetadataIndex, Resolver
from scripts.export_index import export, main

LABEL = RuleLabeller()

HC_HEADER = ["item_id", "bench", "case_number", "parties", "judge", "decision_date",
             "disposal_nature", "cnr", "pdf_link"]
HC_ROWS = [
    ["DH-1", "dhcdb", "W.P.(CRL)/3243/2024",
     "W.P.(CRL)/3243/2024 of ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR.",
     "HON'BLE MR. JUSTICE ANISH DAYAL", "2024-11-29 00:00:00", "", "DLHC010710452024", "a.pdf"],
    ["DH-2", "dhcdb", "CRL.M.C./9181/2023",
     "CRL.M.C./9181/2023 of HARJEET SINGH & ORS. Vs THE STATE GOVT. OF NCT OF DELHI AND ANR.",
     "", "2024-02-08 00:00:00", "", "DLHC010523432023", "b.pdf"],
    ["DH-3", "dhcdb", "", "   ", "", "2024-01-01 00:00:00", "", "DLHC019999992024", "c.pdf"],
]

SC_ROWS = [
    {"title": "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA AND OTHERS",
     "citation": "[2024] 3 S.C.R. 417", "case_id": "2024 INSC 209", "cnr": "ESCR010001482024",
     "decision_date": "2024-03-15", "path": "2024_3_417_420_EN.pdf"},
    {"title": "AMUTHA versus A.R. SUBRAMANIAN", "citation": "[2024] 12 S.C.R. 755",
     "case_id": None, "cnr": "ESCR010007362024", "decision_date": "2024-12-19",
     "path": "2024_12_755_EN.pdf"},
]


def write_hc_csv(path, rows=HC_ROWS, header=HC_HEADER):
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def pipeline(text, *indexes):
    result = Resolver(*indexes).resolve(parse_citation(text))
    return result, LABEL.label(result.to_resolution())


# --- HC CSV form -------------------------------------------------------------------

def test_hc_csv_records(tmp_path):
    out = tmp_path / "hc.jsonl"
    [s] = export([write_hc_csv(tmp_path / "delhi.csv")], "HC-Delhi", out)
    recs = read_jsonl(out)
    assert (s.rows, s.written, s.skipped) == (3, 2, 1)  # blank parties: no title, skipped
    assert recs[0] == {
        "citation": None,
        "title": "W.P.(CRL)/3243/2024 of ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR.",
        "case_id": "W.P.(CRL)/3243/2024", "cnr": "DLHC010710452024",
        "decision_date": "2024-11-29", "court": "HC-Delhi"}


def test_hc_keys_are_cnr_only_in_practice(tmp_path):
    out = tmp_path / "hc.jsonl"
    [s] = export([write_hc_csv(tmp_path / "delhi.csv")], "HC-Delhi", out)
    # case_number is written (as case_id) but the parser has no case-number form,
    # so only the CNR becomes an exact lookup key; the summary says so.
    assert s.present == {"cnr": 2, "case_number": 2}
    assert s.keyed == {"cnr": 2, "case_number": 0}
    idx = MetadataIndex.from_jsonl(out)
    assert idx.by_key(parse_citation("DLHC010523432023").key) == [1]


def test_hc_cnr_resolves_to_real_ok(tmp_path):
    out = tmp_path / "hc.jsonl"
    export([write_hc_csv(tmp_path / "delhi.csv")], "HC-Delhi", out)
    r, d = pipeline("ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR., DLHC010710452024",
                    MetadataIndex.from_jsonl(out))
    assert d.label is Label.REAL_OK and r.matched_by == "citation"
    assert r.record.court == "HC-Delhi"


# --- SC parquet form ---------------------------------------------------------------

@pytest.fixture
def sc_parquet(tmp_path):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    df = pd.DataFrame(SC_ROWS)
    df["decision_date"] = pd.to_datetime(df["decision_date"])  # Timestamp, as in the real export
    path = tmp_path / "sc_2024.parquet"
    df.to_parquet(path)
    return path


def test_sc_parquet_records_and_keys(tmp_path, sc_parquet):
    out = tmp_path / "sc.jsonl"
    [s] = export([sc_parquet], "SC", out)
    recs = read_jsonl(out)
    assert recs[0] == {
        "citation": "[2024] 3 S.C.R. 417",
        "title": "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA AND OTHERS",
        "case_id": "2024 INSC 209", "cnr": "ESCR010001482024",
        "decision_date": "2024-03-15", "court": "SC", "path": "2024_3_417_420_EN.pdf"}
    assert recs[1]["case_id"] is None  # null in parquet -> null in the index
    assert s.keyed == {"citation": 2, "case_id": 1, "cnr": 2}

    idx = MetadataIndex.from_jsonl(out)
    for cite in ("[2024] 3 S.C.R. 417", "2024 INSC 209", "ESCR010001482024"):
        assert idx.by_key(parse_citation(cite).key) == [0], cite


def test_sc_parquet_path_column_is_optional(tmp_path):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    src = tmp_path / "no_path.parquet"
    pd.DataFrame(SC_ROWS).drop(columns=["path"]).to_parquet(src)
    out = tmp_path / "sc.jsonl"
    export([src], "SC", out)
    assert [r["path"] for r in read_jsonl(out)] == [None, None]
    assert MetadataIndex.from_jsonl(out).record(0).path is None


@pytest.mark.parametrize("text,label", [
    ("Association for Democratic Reforms v. Union of India, [2024] 3 S.C.R. 417", Label.REAL_OK),
    ("Association For Democratic Reforms And Another v. ..., 2024 INSC 209", Label.REAL_OK),
    ("Yash Raj Films Private Limited v. ..., [2024] 3 S.C.R. 417", Label.FAKE_WRONG_CASE),
])
def test_sc_citation_resolves_to_expected_label(tmp_path, sc_parquet, text, label):
    out = tmp_path / "sc.jsonl"
    export([sc_parquet], "SC", out)
    _, d = pipeline(text, MetadataIndex.from_jsonl(out))
    assert d.label is label, d.reason


def test_parquet_without_pandas_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pandas", None)  # import pandas -> ImportError
    p = tmp_path / "sc.parquet"
    p.write_bytes(b"")
    out = tmp_path / "sc.jsonl"
    with pytest.raises(RuntimeError, match="needs pandas and pyarrow"):
        export([p], "SC", out)
    assert not out.exists() and not list(tmp_path.glob("*.tmp"))


# --- inputs, errors, CLI -----------------------------------------------------------

def test_missing_columns_named(tmp_path):
    bad = write_hc_csv(tmp_path / "bad.csv", rows=[], header=["parties", "cnr"])
    with pytest.raises(ValueError, match=r"bad\.csv: missing column\(s\) case_number, decision_date"):
        export([bad], "HC-Delhi", tmp_path / "hc.jsonl")


@pytest.mark.parametrize("name,court,msg", [
    ("meta.json", "SC", r"expected a \.parquet \(SC\) or \.csv \(HC\) file"),
    ("meta.csv", "  ", "--court must be non-empty"),
])
def test_bad_arguments(tmp_path, name, court, msg):
    with pytest.raises(ValueError, match=msg):
        export([tmp_path / name], court, tmp_path / "out.jsonl")


def test_cli_merges_files_and_prints_summary(tmp_path, capsys):
    a = write_hc_csv(tmp_path / "delhi_2023.csv", rows=HC_ROWS[1:2])
    b = write_hc_csv(tmp_path / "delhi_2024.csv", rows=HC_ROWS[:1])
    out = tmp_path / "hc.jsonl"
    assert main(["--court", "HC-Delhi", "-o", str(out), str(a), str(b)]) == 0
    assert [r["cnr"] for r in read_jsonl(out)] == ["DLHC010523432023", "DLHC010710452024"]
    printed = capsys.readouterr().out
    assert f"wrote 2 records to {out} (court HC-Delhi)" in printed
    assert "delhi_2023.csv: 1 rows, 1 written, 0 skipped" in printed
    assert "key cnr: 1 indexed (of 1 non-empty)" in printed
    assert "key case_number: 0 indexed (of 1 non-empty)" in printed


def test_cli_error_exit(tmp_path, capsys):
    assert main(["--court", "SC", "-o", str(tmp_path / "o.jsonl"), str(tmp_path / "x.txt")]) == 2
    assert "error:" in capsys.readouterr().err
