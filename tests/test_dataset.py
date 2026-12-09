"""Loader tests on the real CSVs in the repo (no network, no generated data)."""
import re
from collections import Counter
from pathlib import Path

import pytest

from citebench.dataset import (
    DEFAULT_DATA_DIR, NON_ITEM_FILES, SPLIT_FILES, STANDARD, UNINDEXED_REPORTERS, WEAK,
    Split, load_all, load_split,
)
from citebench.labeller import Label
from citebench.parser import parse_citation

ITEMS = list(load_all())
BY_ID = {it.item_id: it for it in ITEMS}

# S-272 was built from CBIN-R-019, whose seed100 row has no case_id, so the
# INSC variant came out empty. Pinned here so new gaps fail loudly.
KNOWN_EMPTY_CITATIONS = {"CBIN-S-272"}


def _split(s):
    return [it for it in ITEMS if it.split is s]


def test_split_sizes():
    assert len(_split(Split.COURT_DOCUMENTED)) == 16
    assert len(_split(Split.REAL_CANDIDATE)) == 200
    assert len(_split(Split.SYNTHETIC)) == 551


def test_every_csv_is_accounted_for():
    claimed = {p.name for s in Split for pat in SPLIT_FILES[s]
               for p in DEFAULT_DATA_DIR.glob(pat)}
    on_disk = {p.name for p in DEFAULT_DATA_DIR.glob("*.csv")}
    assert on_disk == claimed | set(NON_ITEM_FILES)


def test_item_ids_unique_and_splits_never_mix():
    assert len(BY_ID) == len(ITEMS)
    prefix = {Split.COURT_DOCUMENTED: r"CBIN-F-\d{3}",
              Split.REAL_CANDIDATE: r"CBIN-(R|BH|DH)-\d{3}",
              Split.SYNTHETIC: r"CBIN-S-\d{3}"}
    for it in ITEMS:
        assert re.fullmatch(prefix[it.split], it.item_id), it.item_id


def test_labels_and_provenance():
    for it in ITEMS:
        assert isinstance(it.label, Label)
        assert it.label_status == {Split.COURT_DOCUMENTED: "court",
                                   Split.REAL_CANDIDATE: "prelabel",
                                   Split.SYNTHETIC: "constructed"}[it.split]
    assert {it.label for it in _split(Split.REAL_CANDIDATE)} == {Label.REAL_OK}


def test_court_documented_labels():
    f = {it.item_id: it.label for it in _split(Split.COURT_DOCUMENTED)}
    assert f["CBIN-F-001"] is Label.FAKE_WRONG_CASE
    assert f["CBIN-F-002"] is Label.REAL_WRONG_PARA
    assert f["CBIN-F-003"] is Label.FAKE_INVENTED
    assert f["CBIN-F-016"] is Label.UNVERIFIABLE  # "FAKE_INVENTED + UNSUPPORTED (mixed...)"
    assert BY_ID["CBIN-F-016"].raw_label.startswith("FAKE_INVENTED + UNSUPPORTED")


def test_every_item_with_a_citation_parses():
    missing = {it.item_id for it in ITEMS
               if it.split is not Split.COURT_DOCUMENTED and not it.parse().has_citation}
    assert missing == KNOWN_EMPTY_CITATIONS


def test_sc_seed_round_trips_citation_column():
    for it in ITEMS:
        if it.source_file == "citebench-in_seed100_real_candidates.csv":
            p = it.parse()
            year, volume, page = map(int, re.findall(r"\d+", it.row["citation"]))
            assert (p.reporter, p.year, p.volume, p.page) == ("SCR", year, volume, page)


def test_hc_items_resolve_to_their_cnr():
    for it in ITEMS:
        if it.item_id.startswith(("CBIN-BH", "CBIN-DH")):
            p = it.parse()
            assert p.reporter == "CNR" and p.cnr == it.cnr
            assert p.petitioner and p.respondent


EXPECTED_LABEL = {"T1": Label.FAKE_INVENTED, "T2": Label.FAKE_WRONG_CASE,
                  "T3": Label.REAL_WRONG_PARA, "T5": Label.REAL_OK}
_SUPPORT_GRADE = re.compile(r"Support grade: (SUPPORTS|PARTIAL|DOES_NOT_SUPPORT)\b")


def test_perturbation_type_matches_label():
    batches = [it for it in _split(Split.SYNTHETIC) if it.row.get("perturbation_type")]
    assert len(batches) == 491
    for it in batches:
        if it.perturbation.startswith("T4"):
            # T4 includes SUPPORTS controls: the paragraph does hold the proposition,
            # so the pipeline label is REAL_OK; PARTIAL / DOES_NOT_SUPPORT are UNSUPPORTED.
            [grade] = _SUPPORT_GRADE.findall(it.row["evidence"])
            want = Label.REAL_OK if grade == "SUPPORTS" else Label.UNSUPPORTED
            assert it.label is want, it.item_id
        else:
            assert it.label is EXPECTED_LABEL[it.perturbation[:2]], it.item_id


def test_wrong_para_items_cite_beyond_actual_max_para():
    wrong_para = [it for it in _split(Split.SYNTHETIC) if it.label is Label.REAL_WRONG_PARA]
    assert len(wrong_para) == 77
    for it in wrong_para:
        assert it.cited_para is not None and it.actual_max_para is not None, it.item_id
        assert it.cited_para > it.actual_max_para, it.item_id


def test_wrong_case_items_reuse_base_citation_under_another_name():
    t2 = [it for it in _split(Split.SYNTHETIC) if (it.perturbation or "").startswith("T2")]
    assert len(t2) == 155
    for it in t2:
        p, base = it.parse(), BY_ID[it.base_item].parse()
        assert p.key == base.key, it.item_id
        assert p.petitioner.lower() != base.petitioner.lower(), it.item_id


def test_neutral_variants_match_base_case_id():
    t5 = [it for it in _split(Split.SYNTHETIC) if (it.perturbation or "").startswith("T5")]
    assert len(t5) == 30
    for it in t5:
        if it.item_id in KNOWN_EMPTY_CITATIONS:
            assert BY_ID[it.base_item].row["case_id"] == ""
            continue
        assert it.parse().key == parse_citation(BY_ID[it.base_item].row["case_id"]).key


def test_weak_labels_are_exactly_the_undisprovable_inventions():
    # Spot-check miss CBIN-S-021: an invented SCC citation cannot be disproved from
    # the SCR/INSC/CNR-keyed corpus. Every such item must say so in its CSV row.
    for it in ITEMS:
        want = (it.split is Split.SYNTHETIC and it.label is Label.FAKE_INVENTED
                and it.parse().reporter in UNINDEXED_REPORTERS)
        assert it.label_strength == (WEAK if want else STANDARD), it.item_id
        if want:
            assert it.row["label_strength"] == WEAK, it.item_id  # explicit, not a default
    weak = Counter(it.source_file for it in ITEMS if it.label_strength == WEAK)
    assert weak == {"citebench-in_synthetic_fakes_v0.1.csv": 20,  # S-021..S-040
                    "citebench-in_perturbation_batch1_v0.1.csv": 10,
                    "citebench-in_perturbation_batch3_v0.1.csv": 100}
    assert BY_ID["CBIN-S-021"].label_strength == WEAK


# --- loader behaviour on small fixture CSVs ----------------------------------------

COURT_HEADER = "item_id,citation_as_cited,court_finding,label,source_order,source_url\n"


def _court_csv(tmp_path: Path, label: str) -> Path:
    (tmp_path / SPLIT_FILES[Split.COURT_DOCUMENTED][0]).write_text(
        COURT_HEADER + f'CBIN-F-900,"A v. B, (2015) 2 SCC 1",x,{label},y,z\n', encoding="utf-8")
    return tmp_path


def test_unknown_label_raises(tmp_path):
    with pytest.raises(ValueError, match="CBIN-F-900.*unknown label"):
        list(load_split(Split.COURT_DOCUMENTED, _court_csv(tmp_path, "PROBABLY_FAKE")))


def test_human_label_overrides(tmp_path):
    p = tmp_path / "citebench-in_synthetic_fakes_v0.1.csv"
    p.write_text(
        "item_id,case_name_as_cited,citation_as_cited,true_label,mutation,source_case_ids,"
        "split,human_label,notes,actual_max_para,verification\n"
        "CBIN-S-900,A v. B,(2015) 2 SCC 1,FAKE_INVENTED,m,s,synthetic,UNVERIFIABLE,,,\n",
        encoding="utf-8")
    (tmp_path / "citebench-in_perturbation_batch1_v0.1.csv").write_text(
        "item_id,citation_as_cited,label,base_item,perturbation_type,evidence,"
        "verification,actual_max_para\n", encoding="utf-8")
    [it] = load_split(Split.SYNTHETIC, tmp_path)
    assert it.label is Label.UNVERIFIABLE and it.label_status == "human"
    assert it.text == "A v. B, (2015) 2 SCC 1"


def test_label_strength_column(tmp_path):
    p = tmp_path / "citebench-in_synthetic_fakes_v0.1.csv"
    header = ("item_id,case_name_as_cited,citation_as_cited,true_label,mutation,source_case_ids,"
              "split,human_label,notes,actual_max_para,verification,label_strength\n")
    (tmp_path / "citebench-in_perturbation_batch1_v0.1.csv").write_text(
        "item_id,citation_as_cited,label,base_item,perturbation_type,evidence,"
        "verification,actual_max_para\n"
        "CBIN-S-901,\"A v. B, [2024] 1 S.C.R. 1\",FAKE_INVENTED,x,T1,e,v,\n", encoding="utf-8")
    p.write_text(header + "CBIN-S-900,A v. B,(2015) 2 SCC 1,FAKE_INVENTED,m,s,synthetic,,,,,weak\n",
                 encoding="utf-8")
    a, b = load_split(Split.SYNTHETIC, tmp_path)
    assert a.label_strength == WEAK
    assert b.label_strength == STANDARD  # file without the column
    p.write_text(header + "CBIN-S-900,A v. B,(2015) 2 SCC 1,FAKE_INVENTED,m,s,synthetic,,,,,shaky\n",
                 encoding="utf-8")
    with pytest.raises(ValueError, match="CBIN-S-900.*unknown label_strength"):
        list(load_split(Split.SYNTHETIC, tmp_path))


def test_missing_split_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        list(load_split(Split.REAL_CANDIDATE, tmp_path))
