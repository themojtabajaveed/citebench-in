"""Court guard: a miss counts as a failed lookup only if some index covers the cited court.

The defect: "two independent lookups" counted indexes, not holdings, so with
the Delhi index dropped a real Delhi High Court order missed the SC and Bombay
indexes and read FAKE_INVENTED. The guard (option A, ``citebench.courts`` and
``Resolver.resolve`` step 3) turns such a miss into UNVERIFIABLE; the live eval
backstop (option C, ``scripts.run_live_eval``) refuses to run with a cited
court uncovered unless told to.

Indexes are built from the repo's own data: the SC fixture index and HC
indexes exported (``scripts.export_index``) from the Delhi and Bombay seed
CSVs, 50 real orders each. The resolver tests filter the held-out batch
(batch 13) out before anything is resolved. The live-eval CLI tests (section
C) run the whole benchmark, as tests/test_run_live_eval.py does, and assert
only on the Delhi rows and the coverage counts. No network.
"""
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import pytest

from citebench.courts import HC_BOMBAY, HC_DELHI, SC, court_of, court_of_label
from citebench.dataset import DEFAULT_DATA_DIR, load_all
from citebench.labeller import Label, Resolution, RuleLabeller
from citebench.parser import parse_citation
from citebench.resolver import IndexRecord, MetadataIndex, Resolver
from scripts.export_index import export
from scripts.run_live_eval import main as live_main

ROOT = Path(DEFAULT_DATA_DIR)
FIX = Path(__file__).parent / "fixtures"
LABEL = RuleLabeller()

ITEMS = [it for it in load_all() if not it.source_file.endswith("batch13_v0.1.csv")]
assert not any(it.item_id in {f"CBIN-S-{n}" for n in range(528, 552)} for it in ITEMS)
DELHI = [it for it in ITEMS if it.item_id.startswith("CBIN-DH-")]
BOMBAY = [it for it in ITEMS if it.item_id.startswith("CBIN-BH-")]
SC_CITED = [it for it in ITEMS if court_of(it.parse()) == SC]


@pytest.fixture(scope="module")
def idx(tmp_path_factory):
    d = tmp_path_factory.mktemp("indexes")
    out = {"sc": FIX / "sc_index.jsonl", "delhi": d / "hc_delhi.jsonl", "bombay": d / "hc_bombay.jsonl"}
    export([ROOT / "citebench-in_seed50_delhi_hc_real_candidates.csv"], "HC-Delhi", out["delhi"])
    export([ROOT / "citebench-in_seed50_bombay_hc_real_candidates.csv"], "HC-Bombay", out["bombay"])
    return {k: MetadataIndex.from_jsonl(p) for k, p in out.items()} | {"paths": out}


def label(resolver, item_or_text):
    text = item_or_text if isinstance(item_or_text, str) else item_or_text.text
    r = resolver.resolve(parse_citation(text))
    return r, LABEL.label(r.to_resolution())


def old_label(r):
    """What the labeller said before the guard: every index consulted was a failed lookup."""
    res = replace(r.to_resolution(), uncovered_court=None,
                  failed_lookups=0 if r.record is not None else r.lookups)
    return LABEL.label(res).label


def test_indexes_hold_the_seed_orders(idx):
    assert len(DELHI) == len(BOMBAY) == 50
    assert len(idx["delhi"]) == len(idx["bombay"]) == 50
    assert idx["sc"].courts == {SC}
    assert idx["delhi"].courts == {HC_DELHI} and idx["bombay"].courts == {HC_BOMBAY}


# --- 1. a dropped index never makes its court's real orders FAKE_INVENTED -----------

@pytest.mark.parametrize("dropped,items_of,court", [
    ("delhi", "DELHI", HC_DELHI),
    ("bombay", "BOMBAY", HC_BOMBAY),
    ("sc", "SC_CITED", SC),
])
def test_dropping_a_courts_index_never_reads_its_citations_as_invented(idx, dropped, items_of, court):
    items = globals()[items_of]
    resolver = Resolver(*(idx[k] for k in ("sc", "delhi", "bombay") if k != dropped))
    before, after = [], []
    for it in items:
        r, d = label(resolver, it)
        before.append(old_label(r))
        after.append(d.label)
        assert d.label is not Label.FAKE_INVENTED, (it.item_id, d.reason)
        if r.record is None:
            assert r.uncovered_court == court and r.failed_lookups == 0
            assert d.label is Label.UNVERIFIABLE
            assert d.reason == f"no match, and no index covers court {court}"
    if dropped != "sc":
        # The defect reproduced: without the guard every one of these real
        # orders read FAKE_INVENTED (43 of 50 on tonight's full Delhi run).
        assert before.count(Label.FAKE_INVENTED) == 50
        assert after.count(Label.UNVERIFIABLE) == 50


# --- 2. with every index loaded, the seed orders still resolve ----------------------

def test_all_indexes_loaded_seed_orders_still_read_real_ok(idx):
    resolver = Resolver(idx["sc"], idx["delhi"], idx["bombay"])
    for it in DELHI + BOMBAY:
        r, d = label(resolver, it)
        assert d.label is Label.REAL_OK, (it.item_id, d.reason)
        assert r.matched_by == "citation" and r.uncovered_court is None


# --- 3. the check is not weakened: an invented citation on a covered court ---------

INVENTED_DELHI = [
    "ZORAWAR QUILLFEATHER Vs UNION OF INDIA, DLHC019999992024",     # case number (CNR)
    "Zorawar Quillfeather v. Union of India, 2024:DHC:999999",      # neutral citation
    "Zorawar Quillfeather v. Union of India, 2023 SCC OnLine Del 99999",
]


@pytest.mark.parametrize("text", INVENTED_DELHI)
def test_invented_delhi_citation_reads_fake_invented_with_delhi_and_sc_loaded(idx, text):
    r, d = label(Resolver(idx["sc"], idx["delhi"]), text)
    assert court_of(r.parsed) == HC_DELHI
    assert r.record is None and r.uncovered_court is None and r.failed_lookups == 2
    assert d.label is Label.FAKE_INVENTED, d.reason
    # Loading Bombay as well only adds a lookup.
    r, d = label(Resolver(idx["sc"], idx["delhi"], idx["bombay"]), text)
    assert d.label is Label.FAKE_INVENTED and r.failed_lookups == 3


@pytest.mark.parametrize("text,keep", [
    ("ZORAWAR QUILLFEATHER Vs STATE OF MAHARASHTRA, HCBM039999992024", ("sc", "bombay")),
    ("Zorawar Quillfeather v. Union of India, [2024] 9 S.C.R. 99999", ("sc", "delhi")),
    ("Zorawar Quillfeather v. Union of India, 2024 INSC 99999", ("sc", "bombay")),
])
def test_invented_citations_on_other_covered_courts_still_read_fake_invented(idx, text, keep):
    r, d = label(Resolver(*(idx[k] for k in keep)), text)
    assert d.label is Label.FAKE_INVENTED and r.uncovered_court is None, d.reason


def test_a_delhi_order_missing_from_a_loaded_delhi_index_is_still_counted():
    # Known limit (option D, not built): coverage is per court, not per record
    # or year. A Delhi index that lacks an order still counts as a lookup.
    partial = MetadataIndex.from_records([IndexRecord(title="X Vs Y", cnr="DLHC010000012024",
                                                      court="Delhi HC")])
    sc = MetadataIndex.from_jsonl(FIX / "sc_index.jsonl")
    r, d = label(Resolver(sc, partial), "ZORAWAR QUILLFEATHER Vs UNION OF INDIA, DLHC019999992024")
    assert d.label is Label.FAKE_INVENTED


# --- 4. a court code that is not mapped never reaches FAKE_INVENTED -----------------

@pytest.mark.parametrize("text,court", [
    ("A v. B, 2023 SCC OnLine Mad 1234", "unmapped:SCC OnLine:Mad"),
    ("A v. B, AIR 1990 Cal 12", "unmapped:AIR:Cal"),
    ("A v. B, 2024:MHC:123", "unmapped:HC_NEUTRAL:MHC"),
    ("A Vs B, MHAU010000012024", "unmapped:CNR:MHAU"),
])
def test_unmapped_court_reads_unverifiable(idx, text, court):
    r, d = label(Resolver(idx["sc"], idx["delhi"], idx["bombay"]), text)
    assert court_of(r.parsed) == court and r.uncovered_court == court
    assert d.label is Label.UNVERIFIABLE and court in d.reason


def test_case_name_only_citation_names_no_court_and_is_counted_as_before(idx):
    r, d = label(Resolver(idx["sc"], idx["delhi"]), "Zorawar Quillfeather v. Union of India")
    assert court_of(r.parsed) is None and r.uncovered_court is None
    assert d.label is Label.FAKE_INVENTED and r.failed_lookups == 2


def test_index_without_a_known_court_label_covers_nothing():
    bare = MetadataIndex.from_records([IndexRecord(title="X versus Y")])
    other = MetadataIndex.from_records([IndexRecord(title="P versus Q", court="Tribunal")])
    assert bare.courts == frozenset() and other.courts == frozenset()
    r, d = label(Resolver(bare, other), "Zorawar v. Union of India, [2024] 9 S.C.R. 99999")
    assert r.uncovered_court == SC and d.label is Label.UNVERIFIABLE


def test_declared_courts_override_record_labels():
    recs = [IndexRecord(title="X versus Y", court="whatever")]
    assert MetadataIndex.from_records(recs, courts=[SC]).courts == {SC}
    with pytest.raises(ValueError, match="unknown court"):
        MetadataIndex.from_records(recs, courts=["Madras HC"])


def test_labeller_guard_holds_whatever_the_lookup_count():
    d = LABEL.label(Resolution(matched=False, failed_lookups=3, uncovered_court=HC_DELHI))
    assert d.label is Label.UNVERIFIABLE and HC_DELHI in d.reason
    assert LABEL.label(Resolution(matched=False, failed_lookups=2)).label is Label.FAKE_INVENTED


# --- 5. every seed citation maps to the court its index declares --------------------

def test_every_seed_cnr_prefix_maps_to_its_index_court(idx):
    for items, key in ((DELHI, "delhi"), (BOMBAY, "bombay")):
        for it in items:
            assert court_of(it.parse()) in idx[key].courts, it.item_id
    for k in range(len(idx["sc"])):
        rec = idx["sc"].record(k)
        for v in (rec.citation, rec.case_id, rec.cnr):
            if v:
                assert court_of(parse_citation(v)) in idx["sc"].courts, v


@pytest.mark.parametrize("lab,court", [
    ("SC", SC), ("Supreme Court of India", SC),
    ("Delhi HC", HC_DELHI), ("HC-Delhi", HC_DELHI), ("High Court of Delhi", HC_DELHI),
    ("Bombay HC", HC_BOMBAY), ("HC-Bombay", HC_BOMBAY), ("bombay_high_court", HC_BOMBAY),
    ("Madras HC", None), ("", None), (None, None),
])
def test_court_labels(lab, court):
    assert court_of_label(lab) == court


# --- 6. sweep: the guard only ever demotes FAKE_INVENTED to UNVERIFIABLE ------------

SUBSETS = [c for n in (1, 2, 3) for c in combinations(("sc", "delhi", "bombay"), n)]


@pytest.mark.parametrize("subset", SUBSETS, ids="+".join)
def test_guard_only_demotes_fake_invented_to_unverifiable(idx, subset):
    resolver = Resolver(*(idx[k] for k in subset))
    changed = 0
    for it in ITEMS:
        r = resolver.resolve(it.parse())
        new, old = LABEL.label(r.to_resolution()).label, old_label(r)
        if new is not old:
            changed += 1
            assert (old, new) == (Label.FAKE_INVENTED, Label.UNVERIFIABLE), it.item_id
    if subset == ("sc", "delhi", "bombay"):
        assert changed == 0      # full coverage: no label moves


# --- C. the live eval refuses to run with a cited court uncovered -------------------

def test_live_eval_refuses_when_a_cited_court_has_no_index(idx, tmp_path, capsys):
    out = tmp_path / "live.md"
    argv = ["--sc", str(idx["paths"]["sc"]), "--hc", str(idx["paths"]["bombay"]), "--out", str(out)]
    assert live_main(argv) == 2
    err = capsys.readouterr().err
    assert "HC-Delhi (50 items)" in err and "--allow-missing-court HC-Delhi" in err
    assert not out.exists()


def test_live_eval_with_allowed_missing_court_reports_it(idx, tmp_path):
    out = tmp_path / "live.md"
    assert live_main(["--sc", str(idx["paths"]["sc"]), "--hc", str(idx["paths"]["bombay"]),
                      "--out", str(out), "--allow-missing-court", "HC-Delhi"]) == 0
    report = out.read_text(encoding="utf-8")
    assert "## Courts with no index" in report and "| HC-Delhi | 50 |" in report
    dh_rows = [line for line in report.splitlines() if line.startswith("| CBIN-DH-")]
    assert len(dh_rows) == 50
    assert all("| REAL_OK | UNVERIFIABLE | miss |" in line for line in dh_rows)


def test_live_eval_refuses_an_index_with_no_known_court(tmp_path, capsys):
    bad = tmp_path / "hc_odd.jsonl"
    bad.write_text('{"title": "A Vs B", "cnr": "DLHC010000012024", "court": "Tribunal"}\n',
                   encoding="utf-8")
    assert live_main(["--sc", str(FIX / "sc_index.jsonl"), "--hc", str(bad), "--out", "-"]) == 2
    assert "no known court" in capsys.readouterr().err


def test_full_coverage_report_has_no_gap_section(idx, capsys):
    assert live_main(["--sc", str(idx["paths"]["sc"]), "--hc", str(idx["paths"]["delhi"]),
                      "--hc", str(idx["paths"]["bombay"]), "--out", "-"]) == 0
    assert "Courts with no index" not in capsys.readouterr().out
