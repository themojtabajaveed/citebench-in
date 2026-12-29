# citebench-in
Independent labelled benchmark of real, fabricated and wrong Indian case citations, plus an open reference verifier.

Live demo: https://themojtabajaveed.github.io/citebench-in/. A static page that runs the same rules in your browser. Nothing leaves the page.

## Architecture

```text
 PDF corpus       AWS Open Data: SC metadata (parquet) + judgment PDFs,
     |            HC metadata (CSV)
     v
 extraction       scripts/export_index.py    metadata -> JSONL index
     |            pdftotext / pypdf          judgment PDF -> text
     |            citebench/parser.py        citation string -> ParsedCitation
     v
 labeling         citebench-in_*.csv         767 items, 3 splits: 16 court-documented, 200 pre-labelled, 551 synthetic
     |            citebench/dataset.py       loads splits + label_strength
     v
 retrieval        citebench/resolver.py      exact key, then BM25 on titles
     |            citebench/rag.py           numbered-paragraph chunks, BM25
     v
 generation       citebench/rag.py ground()  grounded verdict quoting the cited
     |                                       paragraph verbatim (extractive,
     |                                       no LLM)
     v
 entailment       rag.judge_support()        coverage, negation, scope,
 verifier                                    conditional, dropped-conjunct rules
     |            citebench/labeller.py      RuleLabeller -> one label
     |            demo/entailment.js         JS port, pinned by conformance test
     v
 eval reports     citebench-in_verifier_eval_report.md   citebench.runner
                  citebench-in_live_eval_report.md       scripts.run_live_eval
                  citebench-in_rag_eval_report.md        scripts.run_rag_eval
                  tests/fixtures/entailment_conformance.json
                  scripts/reproduce.py checks they regenerate
```

The PDF corpus and the full metadata exports stay outside the repo. Everything
from labeling down runs offline on committed data, except the RAG report, which
needs the judgment texts (see "Grounded retrieval (RAG)" below).

## Dataset

767 items in three splits that never mix (`citebench/dataset.py` loads them):

| split | items | files |
|---|---:|---|
| court_documented | 16 | `citebench-in_seed_fake_court_documented.csv` |
| real_candidate | 200 | `citebench-in_seed100_real_candidates.csv` (SC 2024), `citebench-in_seed50_{bombay,delhi}_hc_real_candidates.csv` |
| synthetic | 551 | `citebench-in_synthetic_fakes_v0.1.csv` (60) + perturbation batches 1–13 (491) |

Perturbation batches (`citebench-in_perturbation_batch{N}_v0.1.csv`, picked up by glob; types per `citebench-in_perturbation_generator_design_v0.1.md`):

| batch | items | ids | type |
|---|---:|---|---|
| 1 | 10 | S-061..S-070 | T1 invented |
| 2 | 10 | S-071..S-080 | T2 wrong case (5), T3 wrong para (5) |
| 3 | 100 | S-081..S-180 | T1 invented |
| 4 | 50 | S-181..S-230 | T2 wrong case |
| 5 | 23 | S-231..S-253 | T3 wrong para |
| 6 | 30 | S-254..S-283 | T5 neutral-citation format variant (REAL_OK) |
| 7 | 15 | S-284..S-298 | T4 unsupported proposition: 10 UNSUPPORTED (PARTIAL / DOES_NOT_SUPPORT), 5 REAL_OK controls (SUPPORTS) |
| 8 | 50 | S-299..S-348 | T1 invented |
| 9 | 50 | S-349..S-398 | T2 wrong case |
| 10 | 29 | S-399..S-427 | T3 wrong para |
| 11 | 50 | S-428..S-477 | T2 wrong case |
| 12 | 50 | S-478..S-527 | T1 invented |
| 13 | 24 | S-528..S-551 | T4 unsupported proposition (held-out): 14 UNSUPPORTED, 10 REAL_OK controls |

**Weak labels.** `label_strength` (in `citebench-in_synthetic_fakes_v0.1.csv` and batches 1 and 3; `Item.label_strength`, default `standard`) is `weak` for 130 synthetic FAKE_INVENTED items whose citation is in a reporter the corpus does not index: SCC or SCC OnLine (S-021..S-040, batch 1, 66 of batch 3) or AIR (34 of batch 3). The SC/HC metadata keys on SCR, INSC and CNR only, so nothing in it can show such a citation does not exist, or that it belongs to another judgment (which would make the item FAKE_WRONG_CASE). The label rests on construction alone. A test checks the column against this rule for every synthetic item.

## Human spot-check

A blind 25-item spot-check scored **20/25** agreement with the gold labels. The 5 misses had two causes:

1. **CBIN-F-001, F-002, F-003, F-013** (court-documented): the court's finding was not in the evidence shown, so the reviewer could not verify the label. The runner now appends the `court_finding` column, verbatim, to every court-documented item's recorded source, and the eval report lists all 16 court items with it. No label changed.
2. **CBIN-S-021** (synthetic): its invented SCC citation cannot be disproved from the SCR-keyed corpus. Items with this property are now marked `label_strength = weak` (above).

## Verifier package

`citebench/` is the reference verifier. It is pure Python (3.10+) with no runtime dependencies and makes no network calls.

| module | pipeline stage | what it does |
|---|---|---|
| `parser.py` | 1. Parse | SCC, SCC OnLine, AIR, SCR, INSC, HC neutral and CNR forms → `ParsedCitation` |
| `resolver.py` | 2. Resolve | exact citation-key lookup, then BM25 on titles, against local JSONL metadata indexes → best record + score |
| `labeller.py` | 3–4. Label | `RuleLabeller`: resolution outcome → one label from the guide, with its reason |
| `rag.py` | 4. Paragraph | judgment text → numbered-paragraph chunks, BM25 ranking against the proposition, extractive grounded verdict |
| `dataset.py` | — | loads the three splits from the repo CSVs |
| `runner.py` | — | labels every item from its recorded evidence; writes the eval report |
| `scripts/` | — | live harness: corpus metadata → JSONL index; resolver over every item → live report; RAG eval |

**Index format** (one JSON object per line):

```json
{"citation": "[2024] 3 S.C.R. 417", "title": "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA AND OTHERS", "case_id": "2024 INSC 209", "cnr": "ESCR010001482024", "decision_date": "2024-03-15", "court": "SC", "path": "2024_3_417_420"}
```

`title` is required. `path` (the SC metadata path of the judgment PDF) is read only by the RAG stage. The other keys may be missing, null or empty, and extra keys are ignored. `citation`, `case_id` and `cnr` become exact lookup keys, and `title` is the BM25 text. The BM25 code is a port of `citebench-in_bm25_baseline.py` (k1=1.5, b=0.75) and gives the same scores. The index is built in one streaming pass; records stay on disk and are re-read by byte offset, so a 50k-record export loads in seconds. Give each corpus its own index (`Resolver(sc_index, hc_index)`): a citation that misses both counts as two independent lookups.

```python
from citebench import MetadataIndex, Resolver, RuleLabeller
r = Resolver(MetadataIndex.from_jsonl("sc.jsonl"), MetadataIndex.from_jsonl("hc.jsonl"))
result = r.resolve_text("Yash Raj Films v. ..., [2024] 3 S.C.R. 417")
RuleLabeller().label(result.to_resolution())   # FAKE_WRONG_CASE
```

**Run**

```bash
python -m pip install "pytest>=8"
python -m pytest -v
python -m citebench.runner          # rewrites citebench-in_verifier_eval_report.md
```

**Reproduce**

```bash
python scripts/reproduce.py
```

Regenerates every committed artifact the repo's own data can drive, into a temp directory, and compares each with the committed file byte for byte: the verifier eval report (`citebench.runner`), the live eval report (`scripts.run_live_eval` on the fixture indexes in `tests/fixtures/`) and the entailment conformance file. Offline, standard library only, about 1–2 seconds; CI runs it after pytest. Exit 0 = all identical, 1 = a file differs (the diff is printed), 2 = a stage failed. The only lines allowed to differ are provenance lines, masked before comparing: the index table's name and file columns (they come from the index file name you pass) and, in the RAG report, the count of PDFs fetched in that run. The reports carry no dates or absolute paths. The RAG report is opt-in, because its index and judgment texts are not in the repo: `python scripts/reproduce.py --rag-sc sc.jsonl --rag-cache .rag_cache` replays it offline from a filled cache.

**Live evaluation**

`scripts/` runs the resolver itself over every benchmark item, against metadata indexes you export from the corpus (the exports are not in the repo).

```bash
python -m scripts.export_index --court SC -o sc.jsonl sc_2023.parquet sc_2024.parquet
python -m scripts.export_index --court HC-Delhi -o hc_delhi.jsonl delhi_2024.csv
python -m scripts.run_live_eval --sc sc.jsonl --hc hc_delhi.jsonl --out citebench-in_live_eval_report.md
```

- Input formats: `.parquet` is the SC form (`title, citation, case_id, cnr, decision_date`, and `path` when present) and needs `pip install pandas pyarrow`. `.csv` is the HC form (`parties, case_number, cnr, decision_date, ...`) and needs only the standard library. `--court` is stamped on every record. Rows with no title are skipped. The exporter prints, per file, how many records it wrote and how many values of each key column became exact lookup keys.
- HC records: `parties` becomes the title and `case_number` goes to `case_id`. The parser has no case-number form, so in practice HC records are found by CNR or by BM25 on the title. The export summary shows this as `case_number: 0 indexed`.
- `--hc` can be repeated. Each index counts as one independent lookup, and FAKE_INVENTED needs misses in two. With `--sc` alone, every miss comes out UNVERIFIABLE.
- What the report measures: the per-split and per-label TP/FP/FN, precision and recall of resolver + `RuleLabeller` against the gold labels. It lists every disagreement with the resolver's top candidate and its BM25 score.
- What it does not measure: paragraph existence or proposition support. The index has no paragraph data, so a cited paragraph comes out UNVERIFIABLE and REAL_WRONG_PARA is never predicted. Results also depend on index coverage: a real judgment missing from every index looks invented. This report is different from `python -m citebench.runner`, which replays recorded evidence and queries nothing.

**Current limitations**

- No live lookup in the runner. The runner rebuilds each item's resolution from the `evidence`/`verification` fields already in the CSVs, so the report shows whether the recorded evidence supports each gold label. It does not measure the resolver. Real candidates agree by construction.
- ~~The resolver has not been run against the full SC/HC metadata exports yet.~~ The resolver has been run against all 77 years of SC metadata and the Bombay and Delhi High Court metadata for 2024, on 2026-12-09, 2026-12-18 and 2026-12-26 (`citebench-in_heldout_eval_report.md` §2.3 and §3.4; corrected 2026-12-26). Those runs covered no other High Court and no other HC year. Those exports are not in the repo; `scripts/run_live_eval.py` is the harness for that run. In the repo it is tested on small fixtures only.
- Name agreement is token overlap against the whole title (≥0.6 agrees, ≤0.25 disagrees, in between undecided → UNVERIFIABLE). It does not know abbreviations (`CIT` vs `Commissioner of Income Tax`) or which side a party is on.
- The resolver and the live eval have no paragraph or proposition check: the index has no paragraph data, so a cited paragraph comes out UNVERIFIABLE unless `para_exists` is supplied. The RAG stage below supplies it from the judgment text.
- A citation found by name whose cited reporter string is in no index is reported as ambiguous (UNVERIFIABLE). It is never accepted as REAL_OK.
- Evidence gaps the report surfaces: 40 synthetic v0.1 items have no recorded verification; CBIN-S-272 has an empty `case_id`; most court-documented items have a single SC-only title search, which is one lookup where the pipeline asks for two.

## Grounded retrieval (RAG)

`citebench/rag.py` + `scripts/run_rag_eval.py`. For a benchmark item that names a paragraph, it retrieves the court record and the cited paragraph, and writes a verdict that quotes that paragraph.

**Run.** Build the SC index from the metadata parquet on the same mirror, then run the eval:

```bash
curl -O https://indian-supreme-court-judgments.s3.amazonaws.com/metadata/parquet/year=2024/metadata.parquet
python -m scripts.export_index --court SC -o sc.jsonl metadata.parquet
python -m scripts.run_rag_eval --sc sc.jsonl --out citebench-in_rag_eval_report.md
```

It takes the same `--sc`/`--hc` indexes as `run_live_eval`. PDF to text uses `pdftotext` (poppler) if it is on PATH, else `pypdf`. Each PDF and its text are cached under `.rag_cache/` (gitignored), with one request per second at most, so a rerun fetches nothing. `--offline` never touches the network. The committed report was built with ~~the 2023 and 2024 SC metadata (1,638 records) and fetched 74 judgment PDFs~~ the 2024 SC metadata (782 records) and 79 distinct judgment PDFs (corrected 2026-12-26; the old figures were those of the 2026-12-08 run over 92 items and went out of date when the report was rebuilt on 2026-12-09). A 1,638-record index of the 2023 and 2024 metadata gives the same report body, checked on 2026-12-09 and again on 2026-12-26.

**Pipeline.**

1. Case retrieval: `Resolver` over the metadata indexes, exactly as in the live eval. The SC record's `path` gives the PDF: `https://indian-supreme-court-judgments.s3.amazonaws.com/data/pdf/year=<year>/english/<path>_EN.pdf`.
2. Chunking: `chunk_paragraphs` cuts the judgment into its own numbered paragraphs (below).
3. Ranking: `rank_chunks` scores the paragraphs against the cited proposition with the resolver's BM25 (k1=1.5, b=0.75). The paragraphs form a one-judgment index, so IDF is computed over that judgment.
4. Verdict: `ground` passes `para_exists` (cited para ≤ last paragraph) and the support grade to `RuleLabeller`. It returns the label, the cited paragraph quoted in full with its number (plus BM25's top paragraph when that is a different one), and a statement of whether the proposition is supported.

**Why paragraph chunks.** Indian judgments number their paragraphs, citations pinpoint them ("para 12"), and the labels are paragraph-addressed: REAL_WRONG_PARA asks whether para N exists, and UNSUPPORTED is judged on para N. A paragraph chunk can be named by its number, so the cited one is a lookup. A fixed token window (say 256 tokens with overlap) loses on all three counts. It splits long paragraphs and joins the tail of one to the head of the next, so no window is "para 12". Paragraph existence cannot be read from windows. Support judged on a window mixes in text the citation never pointed at. Windows would only help where paragraph numbering cannot be recovered, and in this eval that never happens.

Chunking rules, all learnt from the real PDFs: start after the "Judgment / Order of the Supreme Court" line, so the headnote's numbering is skipped. Stop at "Result of the case:". Drop page furniture: page numbers, the reporter running head, the case-title running head and footnote blocks at the foot of a page. A paragraph starts at an "N." line that belongs to the longest run of numbers rising by 1, with gaps of up to 3 allowed for numbers lost in extraction.

**Grounded verdict: extractive, no LLM.** `judge_support` uses fixed lexical rules. If under 50% of the proposition's content words are in the paragraph, or a negation appears in only one of the proposition and its best-matching sentence, the grade is DOES_NOT_SUPPORT. If coverage is under 80%, or a number in the proposition is absent from the paragraph, the grade is PARTIAL. Otherwise it is SUPPORTS. The trade-off: this is deterministic, free, offline and fully testable, and every verdict can be traced to a quoted paragraph and a stated rule. But it reads words, not meaning. An LLM (paid API or local model) given the same retrieved paragraph would write a fluent rationale and could catch meaning-level errors. Its output would not be reproducible, it would need its own eval, and it would add cost or a GPU. The retrieval half does not change either way, so a model judge can replace `judge_support` later without touching chunking or ranking.

**Results** (`citebench-in_rag_eval_report.md`, 116 items that name a paragraph: 77 T3/v0.1 wrong-paragraph items and 39 T4 items):

| measure | result |
|---|---:|
| judgment text retrieved | 116/116 |
| right case (resolver record is the cited judgment) | 116/116 |
| right paragraph decision (cited para exists or not, same as recorded) | 116/116 |
| recorded paragraph text found verbatim in the retrieved paragraph (T4) | ~~39/39~~ **37/39** (corrected 2026-12-26; the committed RAG report has said 37/39 since 2026-12-09. The two misses, S-530 and S-532, are recorded quotes that are not in the PDF.) |
| support grade = recorded T4 grade (exact / supported-vs-not) | ~~29/39 (74%) / 33/39 (85%)~~ ~~**31/39 (79%) / 35/39 (90%)**~~ **31/39 (79%) / 34/39 (87%)** (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move S-535 and S-549 to their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS) |
| DEV (batch 7, 15 items): exact / supported-vs-not | 12/15 (80%) / 14/15 (93%) |
| HELD-OUT (batch 13, 24 items): exact / supported-vs-not | ~~17/24 (71%) / 19/24 (79%)~~ ~~**19/24 (79%) / 21/24 (88%)**~~ **19/24 (79%) / 20/24 (83%)** (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move S-535 and S-549 to their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS) (blind second read, 2026-12-29: 19/24 on labels against these items; see the note below) |
| label = gold label | ~~108/116~~ ~~**110/116**~~ ~~**112/116**~~ **111/116** (corrected 2026-12-26; the committed RAG report has said 110/116 since 2026-12-09) (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move S-535 and S-549 to their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS) |

**Blind second read, batch 13 (2026-12-29).** Another Claude session, not a human, graded all 24 held-out items before the gold was opened, saving its grades and their SHA-256 first. It agrees with the labels above on 19 of 24 items and with the exact grades on 11 of 24. The gap is not scattered: all eight grade gaps sit between PARTIAL and DOES_NOT_SUPPORT. Four follow one split in the gold, where a contradicted "only" or "solely" is graded PARTIAL (S-529, S-534, S-540, S-547). Three are count contradictions the gold also grades PARTIAL (S-537, S-539, S-549). One, S-545, the checker marked PARTIAL on low word coverage where the gold says not supported. So two failures of the same kind do carry two different grades and the checker copies one of them, but that split accounts for half the gap rather than all of it. The exact figure therefore measures agreement with one reader's convention. The label figure stands, and it is above the 14/24 that always answering "unsupported" would score. The 24 items come from 21 paragraphs in 5 judgments.

**Held-out caveat, in plain words.** Of the 14 held-out citations that misstate the cited paragraph, the checker labels ~~3 as fine (S-535, S-542, S-549)~~ ~~**1 as fine (S-542)**~~ **2 as fine (S-542, S-550)** (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move S-535 and S-549 to their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS, and so is now labelled fine). Before the 2026-12-10 negation fix it labelled 1 as fine. A "supported" verdict is not proof: read the quoted paragraph. Details in `citebench-in_heldout_eval_report.md`, "Read this first".

**Held-out stress set (batch 15).** `citebench-in_rag_eval_report_batch15.md` has the result on 30 held-out T4 items on 25 paragraphs from 7 SC 2024 judgments. The set was built to include four distortion shapes the rules were known to miss, so it is a stress test, not a sample of real filing errors. The checker caught 13 of the 24 distorted citations and passed 5 of the 6 faithful controls. Because 24 of the 30 items are distorted, always answering "unsupported" would get 24/30 (80%) of labels right; the checker got 18/30 (60%), below that line. Its balanced accuracy is 69%, against a chance level of 50%. A second Claude session, grading blind without the gold, agreed with it on all 30 labels but on 20 of 30 three-way grades, so the exact-grade figure is not settled. It was scored on the rules in this repository, as they stood at `7fa016c`. The items are held out and are not in the repo.

**Failure mode found and fixed: chunking.** The first live run kept a strict rule: a paragraph starts at the next number in sequence, beginning at 1. It found no paragraphs at all in 13 of 92 items and the wrong paragraph count in 3 more, and label agreement was 71/92. There were three causes. pdftotext drops some "1." markers (the judgment opens with "Leave granted." and then "2."). Quoted lists restart the numbering, as in a post-mortem list "1. Incised wound ... 7." inside para 19. Wrapped lines also start with a number ("Section\n6. That is why ..."). Choosing the longest run of rising numbers fixed all of them: text 92/92, paragraph decisions 92/92, agreement 86/92. A second bug, a sentence splitter that broke at "Ors. v. H.N. Rai", hid a negation from the support rules. Making it abbreviation-aware brought agreement to 87/92.

**Entailment rules (M8).** `judge_support` now has three qualifier/scope fidelity rules, each deterministic and purely lexical:

1. **Scope restriction** — a word like "only", "solely" in the proposition that the paragraph lacks (e.g. S-291: "only requirement" vs "sine qua non").
2. **Absolute vs conditional** — an absolute negator ("never", "always") in the proposition weakened by a conditional ("if", "however") in the best-matching sentence (e.g. S-292).
3. **Dropped conjunct** — a number conjoined with another in the paragraph that the proposition omits (e.g. S-294: "Sections 148 and 302" cited as "Section 302"; S-285: directions "(i) through (vi)" with "(iv)" dropped).

These improved DEV from 9/15 → 12/15 exact (10/15 → 14/15 supported-vs-not) with no regressions on control items. The held-out set (batch 13, 24 fresh T4 items from 5 SC 2024 judgments not seen during rule development) scores ~~17/24 exact, 19/24 supported-vs-not~~ ~~**19/24 exact, 21/24 supported-vs-not**~~ **19/24 exact, 20/24 supported-vs-not** (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move S-535 and S-549 to their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS). DEV items still failing: S-288 (sub-grade: negation rules produce DOES_NOT_SUPPORT where gold is PARTIAL), S-292 (sub-grade: rules produce PARTIAL where gold is DOES_NOT_SUPPORT), S-297 (dropped verb phrase "do the needful" — not catchable by the number-based conjunct rule).

**Data finding: recorded paragraph counts.** 22 of the ~~74~~ **79** judgments (corrected 2026-12-26; 74 was the 2026-12-08 run's count) have a recorded `actual_max_para` that differs from their real last paragraph. In 11, the recorded number is a quoted number outside the judgment's own run of numbers. For example, CBIN-S-044 records 478, a quoted paragraph of another judgment, but the judgment ends at para 60. In the other 11, all from batch 10, the text has no paragraph of that number at all. For example, CBIN-S-408 records 12, "tail 10,11,12 confirmed", but the PDF ends at para 11. No gold label changes, because every cited paragraph is beyond both counts. The CSVs are left as they are, and the report lists all 22.

Tests: `tests/test_rag.py` and `tests/test_run_rag_eval.py`. They cover chunking, ranking, support and the verdict, using the unedited pdftotext output of four real judgments in `tests/fixtures/judgments/`. No network is used.

## Demo

`demo/` is a static page for trying the entailment rules by hand. Paste a citation claim (the proposition) and the passage it cites, or pick one of five bundled examples, and it shows the verdict, the rule that decided it, the coverage, the best-matching sentence and the missing words.

**Open it:** open `demo/index.html` in a browser, straight from the checkout (double-click it, or `xdg-open demo/index.html` / `open demo/index.html`). There is no build step and no server. The page has no dependencies and makes no network calls; its Content-Security-Policy blocks them.

- `demo/entailment.js` is a JavaScript port of `judge_support` (including the three M8 rules). It returns the same grade, coverage, missing words, best-matching sentence and reason string as the Python.
- Verdicts: **entailed** = SUPPORTS. **scope_restricted**, **absolute_vs_conditional** and **dropped_conjunct** are the PARTIAL grades from the three M8 rules. **neutral** covers every other outcome: under 50% coverage, a negation on one side only or a negation in another sentence (DOES_NOT_SUPPORT), and a number tied to the wrong words, under 80% coverage or a missing number (PARTIAL).
- The five examples in `demo/examples.js` are **synthetic**. Their text is invented and comes from no judgment. There is one per verdict.

**Conformance.** `python -m scripts.gen_entailment_conformance` runs the Python judge over 401 cases and writes `tests/fixtures/entailment_conformance.json`. The cases are every T4 item with a recorded paragraph quote (39), the fixture-paragraph pairs and literal strings from `tests/test_rag.py`, the demo examples, a coverage grid that checks percent rounding and both thresholds, and edge cases where Python and JavaScript differ: whitespace classes, `strip`, code-point length and ties in `max`. `node tests/js/entailment_conformance.js` runs the port over the same inputs and must match every field. `tests/test_demo_conformance.py` runs that script under pytest, and also checks that the JSON matches what the Python produces now, so a rule change in `rag.py` fails until the port is updated. When node is not installed the test is skipped. CI sets `CITEBENCH_REQUIRE_NODE=1`, so on the runner a missing node is a failure, not a skip.

## Data and attribution

The benchmark is built on two public court-data datasets:

- **Indian Supreme Court Judgments** ([AWS Open Data Registry](https://registry.opendata.aws/indian-supreme-court-judgments/)), licence [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/): Supreme Court metadata and judgment PDFs, used for the SC real candidates, the live eval and the RAG eval.
- **Indian High Court Judgments** ([AWS Open Data Registry](https://registry.opendata.aws/indian-high-court-judgments/)): High Court metadata, used for the Bombay and Delhi HC real candidates.

The four judgment texts under `tests/fixtures/judgments/` are unedited extracts of Supreme Court judgments from the first dataset. Court judgments are themselves free of copyright in India (Section 52(1)(q) of the Copyright Act 1957). The benchmark CSVs, reports, labels and code in this repo are original work and are released under the MIT licence (see `LICENSE`).
