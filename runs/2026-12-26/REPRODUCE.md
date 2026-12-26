# Run output, 2026-12-26

Transcripts behind every figure in `citebench-in_heldout_eval_report.md` as
corrected on 2026-12-26. No paid API or language model was called. All inputs
are free public data; about 124 MB was downloaded.

## What was run

- The repo at `a78184d` (`main`, 2026-12-22). Its code is identical to `ac7c159`,
  the code of the 2026-12-18 re-run; only docs and tests changed after it.
- For the before/after comparison, the code at `50b8766` (the 2026-12-09 run),
  taken with `git archive`, on the same inputs.
- Python 3.13.18, pdftotext 24.02.0 (poppler), pandas and pyarrow.

## Inputs (fetched 2026-12-26, checksums in `inputs_sha256.txt`)

- `indian-supreme-court-judgments/metadata/parquet/year=Y/metadata.parquet`,
  Y = 1950 to 2026, saved as `inputs/sc/scY.parquet` (43,620 records; `sc2024`
  sha256 `07ce1a08…f653ee`, the same file as every earlier run).
- `indian-high-court-judgments/metadata/parquet/year=2024/court=27_1/` benches
  hcaurdb, hcbgoa, kolhcdb, newas, newos, saved in `inputs/hc_bombay/` (69,987).
- `indian-high-court-judgments/metadata/parquet/year=2024/court=7_26/bench=dhcdb/`,
  saved as `inputs/hc_delhi/dhcdb.parquet` (50,462).
- The 79 judgment PDFs, fetched by `run_rag_eval` into an empty cache
  (checksums in `pdfs_sha256.txt`). Index checksums: `indexes_sha256.txt`.

## Commands (from the repo root; `S` = a scratch folder outside the repo)

```bash
python3 -m pip install pyarrow pytest                       # pyarrow is not in pyproject.toml
python3 -m pytest -q                                        # logs/01
python3 scripts/reproduce.py                                # logs/02

python3 -I runs/2026-12-26/scripts/hc_parquet_to_csv.py $S/hc_bombay_2024.csv $S/inputs/hc_bombay/*.parquet
python3 -I runs/2026-12-26/scripts/hc_parquet_to_csv.py $S/hc_delhi_2024.csv  $S/inputs/hc_delhi/dhcdb.parquet

python3 -m scripts.export_index --court SC -o $S/sc.jsonl $S/inputs/sc/sc2024.parquet            # logs/04
python3 -m scripts.export_index --court SC -o $S/sc_all.jsonl $S/inputs/sc/sc*.parquet
python3 -m scripts.export_index --court HC-Bombay -o $S/hc_bombay.jsonl $S/hc_bombay_2024.csv
python3 -m scripts.export_index --court HC-Delhi  -o $S/hc_delhi.jsonl  $S/hc_delhi_2024.csv

python3 -m scripts.run_rag_eval --sc $S/sc.jsonl --cache-dir $S/rag_cache --out $S/rag.md       # harness_reports/rag_sc2024.md, logs/05
python3 scripts/reproduce.py --rag-sc $S/sc.jsonl --rag-cache $S/rag_cache                       # logs/06: provenance-only
python3 -m scripts.run_live_eval --sc $S/sc_all.jsonl --hc $S/hc_bombay.jsonl --hc $S/hc_delhi.jsonl --out $S/live.md   # harness_reports/live_full.md
python3 -m scripts.run_rag_eval  --sc $S/sc_all.jsonl --hc $S/hc_bombay.jsonl --hc $S/hc_delhi.jsonl --cache-dir $S/rag_cache --offline --out $S/rag_full.md   # harness_reports/rag_full.md

# Figures recomputed from harness output (metrics/)
python3 runs/2026-12-26/scripts/heldout_metrics.py $S/sc.jsonl $S/rag_cache $S/heldout_metrics_sc2024.json        # logs/07
python3 runs/2026-12-26/scripts/whole_benchmark.py $S $S/whole_benchmark_current.json                             # logs/12
python3 -I runs/2026-12-26/scripts/compare_appendix_a.py citebench-in_heldout_eval_report.md $S/heldout_metrics_sc2024.json   # logs/15: 0 of 24 differ

# The same two scripts from a git archive of 50b8766 (logs/08, logs/13, logs/16; item diff in logs/09)

# Checks behind the 2026-12-26 correction notice
python3 runs/2026-12-26/scripts/delhi_dropped_reason.py $S                                         # logs/17 (also from 50b8766)
python3 -m scripts.export_index --court SC -o $S/sc_2023_2024.jsonl $S/inputs/sc/sc2023.parquet $S/inputs/sc/sc2024.parquet
python3 -m scripts.run_rag_eval --sc $S/sc_2023_2024.jsonl --cache-dir $S/rag_cache --offline --out $S/rag_sc2023_2024.md   # logs/18
python3 runs/2026-12-26/scripts/print_cited_paragraph.py . $S/rag_cache/txt/2024_3_627_636_EN.txt 25   # logs/19, S-535
python3 runs/2026-12-26/scripts/print_cited_paragraph.py . $S/rag_cache/txt/2024_5_596_611_EN.txt 3    # logs/19, S-549
```

`logs/10` and `logs/11` hold only the timing of the two full-index runs; their
output is in `harness_reports/`. `logs/14` is the best-matching sentence that
`judge_support` picks for S-535. Paths inside the logs are relative to the
scratch layout used on the day (`../../work/` = `$S`).

## Not committed

The downloaded metadata (about 102 MB), the 79 PDFs (about 22 MB) and the
indexes and CSVs built from them (about 53 MB). They are public or rebuilt by
the commands above, and the checksum files pin them.
