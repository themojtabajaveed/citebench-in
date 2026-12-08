# CiteBench-IN: Retrieval Baseline Design (v0.1)

Purpose: the first stage of the reference verifier is retrieval - given a citation string, find the case it claims to be. This baseline measures how far plain lexical retrieval (BM25) gets on the Delhi HC slice before anything fancier is added.

## Setup

- Corpus: Delhi HC 2024 metadata (50,462 orders, Dattam Labs `indian-high-court-judgments`, court=7_26, bench=dhcdb). Document text = title + CNR + case number + judge.
- Queries: the 50 Delhi seed items (`citebench-in_seed50_delhi_hc_real_candidates.csv`), using the case-name part of each citation as the query text.
- Metric: does the true document (matched by CNR) appear at rank 1 / in top 5 / top 20?
- BM25: standard parameters k1=1.5, b=0.75, implemented in pure Python (no external deps) in `citebench-in_bm25_baseline.py` so the method is auditable.

## What this tells us

- High top-1: lookup is easy and the benchmark's discrimination comes from the label stages, not retrieval.
- Low top-1: retrieval is a real failure mode for checkers, and the benchmark should report retrieval errors separately from label errors.

## Extensions (later)

- Add fuzzy token matching for OCR/typo variants (T5 format-variant queries).
- Same evaluation on SC corpus (SCR vs SCC vs neutral citation forms).
- Embedding retrieval baseline for comparison.
