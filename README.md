# citebench-in
Independent labelled benchmark of real, fabricated and wrong Indian case citations, plus an open reference verifier and MCP server. Private work in progress.

## Verifier package

`citebench/` is the reference verifier. It is pure Python (3.10+) with no runtime dependencies and makes no network calls.

| module | pipeline stage | what it does |
|---|---|---|
| `parser.py` | 1. Parse | SCC, SCC OnLine, AIR, SCR, INSC, HC neutral and CNR forms → `ParsedCitation` |
| `resolver.py` | 2. Resolve | exact citation-key lookup, then BM25 on titles, against local JSONL metadata indexes → best record + score |
| `labeller.py` | 3–4. Label | `RuleLabeller`: resolution outcome → one label from the guide, with its reason |
| `dataset.py` | — | loads the three splits from the repo CSVs |
| `runner.py` | — | labels every item from its recorded evidence; writes the eval report |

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

**Current limitations**

- No live lookup. The runner rebuilds each item's resolution from the `evidence`/`verification` fields already in the CSVs, so the report shows whether the recorded evidence supports each gold label. It does not measure the resolver. Real candidates agree by construction.
- The resolver has not been run against the real SC/HC metadata exports yet; those exports are not in the repo. It is tested on small fixtures only.
- Name agreement is token overlap against the whole title (≥0.6 agrees, ≤0.25 disagrees, in between undecided → UNVERIFIABLE). It does not know abbreviations (`CIT` vs `Commissioner of Income Tax`) or which side a party is on.
- There is no paragraph or proposition check: the index has no paragraph data, so a cited paragraph comes out UNVERIFIABLE unless `para_exists` is supplied.
- A citation found by name whose cited reporter string is in no index is reported as ambiguous (UNVERIFIABLE). It is never accepted as REAL_OK.
- Evidence gaps the report surfaces: 40 synthetic v0.1 items have no recorded verification; CBIN-S-272 has an empty `case_id`; most court-documented items have a single SC-only title search, which is one lookup where the pipeline asks for two.
