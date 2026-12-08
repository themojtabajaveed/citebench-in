"""RAG eval tests: real repo CSVs, fixture index, judgment text from a local cache (no network)."""
import shutil
from pathlib import Path

import pytest

from citebench.labeller import Label, Support
from citebench.resolver import MetadataIndex
from scripts.run_rag_eval import (
    NOTE, TextSource, failure_mode, main, paragraph_items, render_report, run,
)

FIX = Path(__file__).parent / "fixtures"
SC = MetadataIndex.from_jsonl(FIX / "sc_index.jsonl")
ADR_URL = ("https://indian-supreme-court-judgments.s3.amazonaws.com/data/pdf/year=2024/"
           "english/2024_3_417_420_EN.pdf")


def cache_with_fixtures(tmp: Path) -> Path:
    """A cache holding the text of the fixture judgments, as a previous run leaves it."""
    (tmp / "txt").mkdir(parents=True)
    for f in (FIX / "judgments").glob("*.txt"):
        shutil.copy(f, tmp / "txt" / f.name)
    return tmp


@pytest.fixture(scope="module")
def outcomes(tmp_path_factory):
    cache = cache_with_fixtures(tmp_path_factory.mktemp("cache"))
    return run(SC, source=TextSource(cache, offline=True))


def by_id(outcomes):
    return {o.item.item_id: o for o in outcomes}


# --- text source -------------------------------------------------------------------

def test_text_source_fetches_once_then_reads_the_cache(tmp_path):
    calls = []
    text = (FIX / "judgments" / "2024_3_417_420_EN.txt").read_text(encoding="utf-8")

    def fetch(url):
        calls.append(url)
        return b"%PDF-1.7 stand-in bytes"

    src = TextSource(tmp_path, fetch=fetch, to_text=lambda pdf: text, delay=0)
    assert src.text(ADR_URL) == text and src.fetched == 1
    assert (tmp_path / "pdf" / "2024_3_417_420_EN.pdf").exists()
    assert (tmp_path / "txt" / "2024_3_417_420_EN.txt").read_text(encoding="utf-8") == text
    assert TextSource(tmp_path, offline=True).text(ADR_URL) == text   # cache only
    assert calls == [ADR_URL]


def test_text_source_offline_and_bad_payload(tmp_path):
    with pytest.raises(FileNotFoundError, match="not cached"):
        TextSource(tmp_path, offline=True).text(ADR_URL)
    src = TextSource(tmp_path, fetch=lambda url: b"<html>error</html>", delay=0)
    with pytest.raises(ValueError, match="not a PDF"):
        src.text(ADR_URL)
    assert not (tmp_path / "pdf").exists()


# --- run ---------------------------------------------------------------------------

def test_every_paragraph_item_is_evaluated(outcomes):
    items = paragraph_items()
    assert len(outcomes) == len(items) == 92
    assert all(o.item.cited_para is not None for o in outcomes)


def test_items_with_cached_text_are_grounded(outcomes):
    got = by_id(outcomes)
    right = sorted(i for i, o in got.items() if o.fetchable and o.right_case)
    assert right == ["CBIN-S-076", "CBIN-S-231", "CBIN-S-284", "CBIN-S-285",
                     "CBIN-S-286", "CBIN-S-287", "CBIN-S-288", "CBIN-S-289"]
    # Property Owners resolves, but its PDF is not in the offline cache.
    assert got["CBIN-S-399"].result.record is not None
    assert got["CBIN-S-399"].error.startswith("FileNotFoundError: not cached")
    # Nitya Nand is not in the fixture index at all.
    assert got["CBIN-S-293"].error == "case not resolved"


def test_wrong_case_by_name_is_caught(outcomes):
    # "Union Of India And Ors. v. ..., [2024] 2 S.C.R. 91": the citation is not in
    # the 7-record fixture index, and the name pass finds ADR (respondent "UNION OF
    # INDIA"). The citation is unconfirmed, so the label is UNVERIFIABLE, not a
    # paragraph verdict on the wrong judgment.
    o = by_id(outcomes)["CBIN-S-236"]
    assert o.result.matched_by == "name" and o.result.record.citation == "[2024] 3 S.C.R. 417"
    assert not o.right_case and o.decision.label is Label.UNVERIFIABLE
    assert failure_mode(o) == "wrong case retrieved"


@pytest.mark.parametrize("item_id,label,grade", [
    ("CBIN-S-284", Label.REAL_OK, Support.SUPPORTS),
    ("CBIN-S-286", Label.UNSUPPORTED, Support.DOES_NOT_SUPPORT),
    ("CBIN-S-287", Label.REAL_OK, Support.SUPPORTS),
    ("CBIN-S-289", Label.UNSUPPORTED, Support.DOES_NOT_SUPPORT),
])
def test_grounded_labels_match_gold(outcomes, item_id, label, grade):
    o = by_id(outcomes)[item_id]
    assert o.decision.label is label is o.item.label
    assert o.gold_grade is grade and o.verdict.support.support is grade
    assert failure_mode(o) is None


def test_recorded_paragraph_text_is_found_verbatim(outcomes):
    got = by_id(outcomes)
    for i in ("CBIN-S-284", "CBIN-S-285", "CBIN-S-286", "CBIN-S-287", "CBIN-S-288", "CBIN-S-289"):
        assert got[i].recorded_quote and got[i].quote_found, i
    assert got["CBIN-S-231"].recorded_quote is None and got["CBIN-S-231"].quote_found is None


def test_wrong_para_and_paragraph_count(outcomes):
    o = by_id(outcomes)["CBIN-S-231"]                   # para 53 of 43
    assert o.decision.label is Label.REAL_WRONG_PARA and o.existence_right
    assert o.verdict.max_para == o.item.actual_max_para == 43
    assert o.recorded_line is True                       # "43." is in the text


def test_failure_modes(outcomes):
    got = by_id(outcomes)
    assert failure_mode(got["CBIN-S-285"]) == "support over-read: PARTIAL judged SUPPORTS"
    assert failure_mode(got["CBIN-S-288"]) == "support sub-grade: PARTIAL judged DOES_NOT_SUPPORT"
    assert failure_mode(got["CBIN-S-293"]) == "judgment text not retrieved (case not resolved)"
    assert got["CBIN-S-287"].para_rank == 1 and got["CBIN-S-289"].para_rank > 1


# --- report ------------------------------------------------------------------------

def test_report_sections_and_numbers(outcomes):
    report = render_report(outcomes, [("sc_index.jsonl", SC)])
    assert report.startswith("# CiteBench-IN RAG eval report") and NOTE in report
    for heading in ("## Retrieval", "## Groundedness against the T4 support grades",
                    "## Agreement with gold labels", "## Failure modes",
                    "## Grounded verdicts (items with a proposition)"):
        assert heading in report
    assert "Judgment text retrieved: 11/92 (12%), from 2 distinct judgment PDFs" in report
    assert "| right case (resolver record is the cited judgment, name agrees) | 8/11 (73%) |" in report
    assert "| retrieved paragraph contains the recorded paragraph text verbatim | 6/6 (100%) |" in report
    assert "| CBIN-S-399 | FileNotFoundError: not cached (offline): 2024_11_1_324_EN.pdf |" in report
    assert "### CBIN-S-286 (gold UNSUPPORTED)" in report
    assert "¶3 (cited): \"Mr Amit Sharma, counsel appearing on behalf of the ECI" in report


def test_cli_offline(tmp_path, capsys):
    cache = cache_with_fixtures(tmp_path / "cache")
    out = tmp_path / "rag.md"
    assert main(["--sc", str(FIX / "sc_index.jsonl"), "--cache-dir", str(cache),
                 "--offline", "--out", str(out)]) == 0
    assert f"wrote {out}" in capsys.readouterr().out
    assert "| sc_index | sc_index.jsonl | 7 |" in out.read_text(encoding="utf-8")


def test_cli_bad_index(tmp_path, capsys):
    assert main(["--sc", str(tmp_path / "missing.jsonl"), "--offline", "--out", "-"]) == 2
    assert "error:" in capsys.readouterr().err
