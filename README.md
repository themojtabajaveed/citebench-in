# citebench-in
Independent labelled benchmark of real, fabricated and wrong Indian case citations, plus an open reference verifier and MCP server. Private work in progress.

## Dataset

743 items in three splits that never mix (`citebench/dataset.py` loads them):

| split | items | files |
|---|---:|---|
| court_documented | 16 | `citebench-in_seed_fake_court_documented.csv` |
| real_candidate | 200 | `citebench-in_seed100_real_candidates.csv` (SC 2024), `citebench-in_seed50_{bombay,delhi}_hc_real_candidates.csv` |
| synthetic | 527 | `citebench-in_synthetic_fakes_v0.1.csv` (60) + perturbation batches 1–12 (467) |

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
| `dataset.py` | — | loads the three splits from the repo CSVs |
| `runner.py` | — | labels every item from its recorded evidence; writes the eval report |
| `scripts/` | — | live harness: corpus metadata → JSONL index; resolver over every item → live report |

**Index format** (one JSON object per line):

```json
{"citation": "[2024] 3 S.C.R. 417", "title": "ASSOCIATION FOR DEMOCRATIC REFORMS AND ANOTHER versus UNION OF INDIA AND OTHERS", "case_id": "2024 INSC 209", "cnr": "ESCR010001482024", "decision_date": "2024-03-15", "court": "SC"}
```

`title` is required. The other keys may be missing, null or empty, and extra keys are ignored. `citation`, `case_id` and `cnr` become exact lookup keys, and `title` is the BM25 text. The BM25 code is a port of `citebench-in_bm25_baseline.py` (k1=1.5, b=0.75) and gives the same scores. The index is built in one streaming pass; records stay on disk and are re-read by byte offset, so a 50k-record export loads in seconds. Give each corpus its own index (`Resolver(sc_index, hc_index)`): a citation that misses both counts as two independent lookups.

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

**Live evaluation**

`scripts/` runs the resolver itself over every benchmark item, against metadata indexes you export from the corpus (the exports are not in the repo).

```bash
python -m scripts.export_index --court SC -o sc.jsonl sc_2023.parquet sc_2024.parquet
python -m scripts.export_index --court HC-Delhi -o hc_delhi.jsonl delhi_2024.csv
python -m scripts.run_live_eval --sc sc.jsonl --hc hc_delhi.jsonl --out citebench-in_live_eval_report.md
```

- Input formats: `.parquet` is the SC form (`title, citation, case_id, cnr, decision_date, path`) and needs `pip install pandas pyarrow`. `.csv` is the HC form (`parties, case_number, cnr, decision_date, ...`) and needs only the standard library. `--court` is stamped on every record. Rows with no title are skipped. The exporter prints, per file, how many records it wrote and how many values of each key column became exact lookup keys.
- HC records: `parties` becomes the title and `case_number` goes to `case_id`. The parser has no case-number form, so in practice HC records are found by CNR or by BM25 on the title. The export summary shows this as `case_number: 0 indexed`.
- `--hc` can be repeated. Each index counts as one independent lookup, and FAKE_INVENTED needs misses in two. With `--sc` alone, every miss comes out UNVERIFIABLE.
- What the report measures: the per-split and per-label TP/FP/FN, precision and recall of resolver + `RuleLabeller` against the gold labels. It lists every disagreement with the resolver's top candidate and its BM25 score.
- What it does not measure: paragraph existence or proposition support. The index has no paragraph data, so a cited paragraph comes out UNVERIFIABLE and REAL_WRONG_PARA is never predicted. Results also depend on index coverage: a real judgment missing from every index looks invented. This report is different from `python -m citebench.runner`, which replays recorded evidence and queries nothing.

**Current limitations**

- No live lookup in the runner. The runner rebuilds each item's resolution from the `evidence`/`verification` fields already in the CSVs, so the report shows whether the recorded evidence supports each gold label. It does not measure the resolver. Real candidates agree by construction.
- The resolver has not been run against the full SC/HC metadata exports yet. Those exports are not in the repo; `scripts/run_live_eval.py` is the harness for that run. It is tested on small fixtures only.
- Name agreement is token overlap against the whole title (≥0.6 agrees, ≤0.25 disagrees, in between undecided → UNVERIFIABLE). It does not know abbreviations (`CIT` vs `Commissioner of Income Tax`) or which side a party is on.
- There is no paragraph or proposition check: the index has no paragraph data, so a cited paragraph comes out UNVERIFIABLE unless `para_exists` is supplied.
- A citation found by name whose cited reporter string is in no index is reported as ambiguous (UNVERIFIABLE). It is never accepted as REAL_OK.
- Evidence gaps the report surfaces: 40 synthetic v0.1 items have no recorded verification; CBIN-S-272 has an empty `case_id`; batches 7, 8 and 12 (115 items) record verification methods the runner does not parse yet (`manual paragraph read`, `name+citation lookup`), so they come out UNVERIFIABLE; most court-documented items have a single SC-only title search, which is one lookup where the pipeline asks for two.
