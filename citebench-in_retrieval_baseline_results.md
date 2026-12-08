# Retrieval baseline results (2026-12-08, BM25 on Delhi HC 2024 slice)

Ran `citebench-in_bm25_baseline.py`: 50 Delhi seed queries (case-name text) against the 50,462-order Delhi HC 2024 metadata corpus, truth matched by CNR.

- top-1: 38/50 (76%)
- top-5: 48/50 (96%)
- top-20: 50/50 (100%)
- miss: 0

Read: lexical retrieval alone finds the right order for most plain case-name queries, but 24% do not land at rank 1. A checker that takes the top hit blindly would point at the wrong case about a quarter of the time, before any labelling. The benchmark should therefore score retrieval (which case was resolved) separately from labelling (is the citation real/wrong/unsupported). Failure examples to inspect first: CBIN-DH-009 (rank 9), CBIN-DH-045 (rank 8), CBIN-DH-038/041 (rank 3).

Per-query ranks are printed by the script; rerun: `python3 citebench-in_bm25_baseline.py` (expects delhi_meta_2024.parquet and the seed CSV paths from the script header).
