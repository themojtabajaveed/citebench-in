"""Resolver tests: parser -> resolver -> labeller on small fixture indexes (no network)."""
import json
import math
from collections import Counter
from pathlib import Path

import pytest

from citebench.labeller import Label, RuleLabeller
from citebench.parser import parse_citation
from citebench.resolver import (
    IndexRecord, MetadataIndex, Resolver, iter_index, name_agreement, tok,
)

FIX = Path(__file__).parent / "fixtures"
SC = MetadataIndex.from_jsonl(FIX / "sc_index.jsonl")
HC = MetadataIndex.from_jsonl(FIX / "hc_index.jsonl")
BOTH = Resolver(SC, HC)
LABEL = RuleLabeller()


def pipeline(text, resolver=BOTH, **res_kw):
    result = resolver.resolve(parse_citation(text))
    return result, LABEL.label(result.to_resolution(**res_kw))


@pytest.mark.parametrize("text,label,matched_by,title_start", [
    # real SC citation, name agrees
    ("Association for Democratic Reforms v. Union of India, [2024] 3 S.C.R. 417",
     Label.REAL_OK, "citation", "ASSOCIATION FOR DEMOCRATIC"),
    # T5: neutral citation resolves through the record's case_id
    ("Association For Democratic Reforms And Another v. ..., 2024 INSC 209",
     Label.REAL_OK, "citation", "ASSOCIATION FOR DEMOCRATIC"),
    # T2: real citation, someone else's name
    ("Yash Raj Films Private Limited v. ..., [2024] 3 S.C.R. 417",
     Label.FAKE_WRONG_CASE, "citation", "ASSOCIATION FOR DEMOCRATIC"),
    # T1: invented, missed by both indexes = two independent lookups
    ("Deviprasad v. Devgiri Alloys Pvt. Ltd., (2022) 8 SCC 616",
     Label.FAKE_INVENTED, None, None),
    # HC order by CNR, found in the second index
    ("ANIL GUPTA & ORS. Vs STATE GOVT. OF NCT OF DELHI AND ANR., DLHC010710452024",
     Label.REAL_OK, "citation", "ANIL GUPTA"),
    # name only, no citation string: BM25 + name agreement
    ("CIT Madras v. Sri Meenakshi Mills", Label.REAL_OK, "name", "CIT MADRAS"),
    # case exists by name, but the cited SCC string is in no index -> ambiguous
    ("Parvin Kumar Jain v. Anju Jain, (2024) 9 SCC 100", Label.UNVERIFIABLE, "name", "PARVIN"),
    # T3 shape: paragraph cited, index has no paragraph data -> not checked
    ("Parvin Kumar Jain v. ..., [2024] 12 S.C.R. 543, para 53",
     Label.UNVERIFIABLE, "citation", "PARVIN"),
    # half the cited name matches: undecided, not guessed
    ("Parvin Sharma v. ..., [2024] 12 S.C.R. 543", Label.UNVERIFIABLE, "citation", "PARVIN"),
    # citation with no case name: agreement cannot be judged
    ("[2024] 11 S.C.R. 1", Label.UNVERIFIABLE, "citation", "PROPERTY OWNERS"),
])
def test_pipeline(text, label, matched_by, title_start):
    result, decision = pipeline(text)
    assert decision.label is label, decision.reason
    assert result.matched_by == matched_by
    if title_start:
        assert result.record.title.startswith(title_start)
    else:
        assert result.record is None and result.failed_lookups == 2


def test_paragraph_check_result_feeds_the_labeller():
    _, d = pipeline("Parvin Kumar Jain v. ..., [2024] 12 S.C.R. 543, para 53", para_exists=False)
    assert d.label is Label.REAL_WRONG_PARA
    _, d = pipeline("Parvin Kumar Jain v. ..., [2024] 12 S.C.R. 543, para 5", para_exists=True)
    assert d.label is Label.REAL_OK


def test_one_index_is_one_lookup():
    result, d = pipeline("Deviprasad v. Devgiri Alloys Pvt. Ltd., (2022) 8 SCC 616", Resolver(SC))
    assert result.failed_lookups == 1
    assert d.label is Label.UNVERIFIABLE


def test_result_carries_score_and_candidates():
    r = BOTH.resolve_text("Harjeet Singh v. State of NCT of Delhi")
    assert r.matched_by == "name" and r.index == "hc_index"
    assert r.record.cnr == "DLHC010523432023"
    assert r.score > 0 and r.candidates[0][1] >= r.candidates[-1][1]

    miss = BOTH.resolve_text("Deviprasad v. State of Maharashtra")
    assert miss.record is None and miss.candidates  # "state", "maharashtra" hit, name does not agree
    assert all(s1 >= s2 for (_, s1), (_, s2) in zip(miss.candidates, miss.candidates[1:]))


def test_key_collision_is_ambiguous():
    rec = IndexRecord(title="A versus B", citation="[2024] 3 S.C.R. 417")
    dup = IndexRecord(title="C versus D", citation="[2024] 3 S.C.R. 417")
    r, d = pipeline("A v. B, [2024] 3 S.C.R. 417", Resolver(MetadataIndex.from_records([rec, dup])))
    assert r.ambiguous and d.label is Label.UNVERIFIABLE


def test_name_agreement():
    p = parse_citation("Association for Democratic Reforms v. Union of India, [2024] 3 S.C.R. 417")
    assert name_agreement(p, "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA") == 1
    assert name_agreement(p, "PARVIN KUMAR JAIN versus ANJU JAIN") == 0
    assert name_agreement(parse_citation("[2024] 3 S.C.R. 417"), "anything") is None


# --- BM25 port ---------------------------------------------------------------------

def _baseline_scores(titles, query):
    """citebench-in_bm25_baseline.py scoring, verbatim, over titles only."""
    docs = [tok(t) for t in titles]
    N = len(docs)
    df = Counter(t for d in docs for t in set(d))
    avgdl = sum(map(len, docs)) / N
    k1, b = 1.5, 0.75
    out = []
    for d in docs:
        tf, s = Counter(d), 0.0
        for t in tok(query):
            f = tf.get(t, 0)
            if f:
                idf = math.log((N - df[t] + 0.5) / (df[t] + 0.5) + 1)
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(d) / avgdl))
        out.append(s)
    return out


@pytest.mark.parametrize("query", ["state of maharashtra", "jain jain", "anil gupta delhi", "zzz"])
def test_bm25_matches_baseline(query):
    titles = [r.title for _, r in iter_index(FIX / "sc_index.jsonl")] + \
             [r.title for _, r in iter_index(FIX / "hc_index.jsonl")]
    idx = MetadataIndex.from_records(IndexRecord(title=t) for t in titles)
    got = idx.scores(query)
    for i, want in enumerate(_baseline_scores(titles, query)):
        assert got.get(i, 0.0) == pytest.approx(want, abs=1e-12)


# --- index format and streaming ----------------------------------------------------

def test_jsonl_and_in_memory_index_agree():
    recs = [r for _, r in iter_index(FIX / "sc_index.jsonl")]
    mem = MetadataIndex.from_records(recs)
    assert len(SC) == len(mem) == 14  # blank line skipped
    assert [SC.record(i) for i in range(len(SC))] == recs
    assert SC.scores("jain") == mem.scores("jain")
    meenakshi = recs[5]
    assert meenakshi.case_id is None and meenakshi.cnr is None and meenakshi.decision_date is None


def test_records_are_read_lazily_from_disk(tmp_path):
    p = tmp_path / "idx.jsonl"
    p.write_text(json.dumps({"title": "OLD TITLE versus X"}) + "\n", encoding="utf-8")
    idx = MetadataIndex.from_jsonl(p)
    p.write_text(json.dumps({"title": "NEW TITLE versus X"}) + "\n", encoding="utf-8")
    assert idx.record(0).title == "NEW TITLE versus X"  # fetched by offset, not cached


@pytest.mark.parametrize("line,msg", [
    ("{not json", r"bad\.jsonl:2: invalid JSON"),
    ('["a list"]', r"bad\.jsonl:2: expected a JSON object"),
    ('{"citation": "[2024] 3 S.C.R. 417"}', r"bad\.jsonl:2: 'title' must be"),
    ('{"title": "   "}', r"bad\.jsonl:2: 'title' must be"),
])
def test_bad_lines_name_file_and_line(tmp_path, line, msg):
    p = tmp_path / "bad.jsonl"
    p.write_text('{"title": "A versus B"}\n' + line + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=msg):
        MetadataIndex.from_jsonl(p)


def test_streams_a_50k_record_export(tmp_path):
    p = tmp_path / "big.jsonl"
    with p.open("w", encoding="utf-8") as fh:
        for i in range(50_000):
            fh.write(json.dumps({"citation": f"[2024] {i % 12 + 1} S.C.R. {i}",
                                 "title": f"PARTY{i} versus STATE OF MAHARASHTRA",
                                 "case_id": f"2024 INSC {i}", "cnr": None,
                                 "decision_date": "2024-01-01", "court": "SC"}) + "\n")
    idx = MetadataIndex.from_jsonl(p)
    assert len(idx) == 50_000
    r, d = pipeline("Party41999 v. State of Maharashtra, 2024 INSC 41999", Resolver(idx))
    assert r.record.citation == "[2024] 12 S.C.R. 41999" and d.label is Label.REAL_OK
    r, d = pipeline("Party7 v. State of Maharashtra", Resolver(idx))
    assert r.matched_by == "name" and r.record.title.startswith("PARTY7 ")


def test_resolver_needs_an_index():
    with pytest.raises(ValueError):
        Resolver()
