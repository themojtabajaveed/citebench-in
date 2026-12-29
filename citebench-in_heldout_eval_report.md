# CiteBench-IN held-out evaluation and error analysis

This report is in a public repository, so anyone with the link can read it.
This is task 11 of the project plan: the held-out evaluation, with an error
analysis and a plain account of where the verifier fails. It was first run on
**2026-12-09**, on the repo at commit `50b8766`, and re-run on **2026-12-18**
at commit `ac7c159`, after the negation fix described in the correction
notice. Every number below comes from the 2026-12-18 run. On **2026-12-26**
every harness number was re-run at commit `a78184d`, which has the same code
as `ac7c159`, and all of them reproduced exactly. That check also found
figures in this text that the 2026-12-18 revision had not updated. They are
corrected in place: the old figure is struck through and kept beside the new
one, with the dates, and the second correction notice lists every one.
Wherever a claim rests on my own reading of an item rather than on harness
output, the text says so.

## Read this first: ~~3~~ ~~**1**~~ **2** of the 14 distorted propositions pass as fine

The held-out set has 14 citations that misstate what the cited paragraph
says. **The checker labels ~~3~~ ~~1~~ 2 of those 14 as fine** (REAL_OK, meaning the
paragraph supports the proposition): ~~CBIN-S-535, CBIN-S-542 and CBIN-S-549~~
~~**CBIN-S-542**~~ **CBIN-S-542 and CBIN-S-550** (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move CBIN-S-535 to DOES_NOT_SUPPORT and CBIN-S-549 to PARTIAL, their gold grades) (corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so CBIN-S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS, and so is now labelled fine; see the third correction notice).
**Before the negation fix it labelled 1 of the 14 as fine** (CBIN-S-542, in
the 2026-12-09 run).

So the fix made the checker more likely to tell you that a misstated
proposition is supported. A "supported" verdict is not proof: read the
paragraph it quotes before you rely on it.

The fix also cut false alarms. It now flags 2 of the 10 accurate control
citations as unsupported, against 4 of 10 on 2026-12-09. The totals went up
or stayed level (exact grade 15/24 to 17/24, label agreement 19/24 both
times), but the errors moved toward the kind that costs a lawyer more. With
24 items these counts are small (§4).

Source: the 2026-12-09 code (`50b8766`) and the current code, run on the same
inputs on 2026-12-26, in `runs/2026-12-26/logs/08_heldout_metrics_code_50b8766.log`
and `runs/2026-12-26/logs/07_heldout_metrics.log` (§7).

## Correction notice (added after the first run; re-run done 2026-12-18)

**Disclosed correction, not tuning:** the negation rule no longer reads the
"No." of case numbers as a negation, which changes the support grade of
held-out paragraphs that contain case numbers. The fix was written from the
defect description and the non-held-out fixture judgments, not fitted to
held-out results.

- **What changed.** Finding H1 (section 3.1 of the 2026-12-09 report) is fixed
  in `citebench/rag.py` and in its JavaScript port, `demo/entailment.js`. A
  dotted "No." or "No(s)." followed by a digit, or a capitalised "No" followed
  by a number after another word, is no longer a negation. Forms that are not
  clearly a case number stay negations.
- **Held-out re-run: done.** The same inputs were rebuilt from the public
  sources: SC metadata for 2024 (782 records) and all 77 SC years (43,610
  records now, against 43,596 in the 2026-12-09 table below), Bombay HC 69,987
  and Delhi HC 50,462 unchanged. ~~The 79 judgment PDFs were fetched again~~
  **35 of the 79 judgment PDFs were fetched from the mirror and 44 were read
  from a local cache** (corrected 2026-12-26: the harness's own count in the
  RAG report committed from this run, item 6 of the second notice) and
  both harnesses were re-run on 2026-12-18 at commit `ac7c159`. The fix moved
  the held-out exact support grade from 15/24 to 17/24; label agreement stayed
  at 19/24 and the whole-benchmark figure stayed at 712/767. ~~One held-out item
  regressed (CBIN-S-535, section 3.1).~~ **Two held-out labels regressed,
  CBIN-S-535 and CBIN-S-549, and two controls were fixed, CBIN-S-528 and
  CBIN-S-533, which is why label agreement stayed at 19/24** (corrected
  2026-12-26, item 2 of the second notice). Every number below is from the re-run.
- **The court guard cannot move held-out results.** It also landed after the
  first run: a miss now counts as a failed lookup only where a loaded index
  covers the cited court (see section 3.4). But all 24 held-out items cite SCR,
  a Supreme Court reporter, and the SC index is always loaded.

## Second correction notice (2026-12-26)

On 2026-12-26 both harnesses were re-run from fresh downloads at commit
`a78184d` (same code as `ac7c159`), and the 2026-12-09 code (`50b8766`) was run
on the same inputs. Every harness number in the 2026-12-18 text reproduced.
The figures below did not: the 2026-12-18 revision left them at their
2026-12-09 values, or stated them wrongly. Each is corrected where it
appears, with the old figure struck through beside the new one. No code,
threshold or data file changed, and no result moved.

1. **§2.1, TN Medical Services Corp. by judgment:** ~~4/4~~ **3/4**. 4/4 was the
   2026-12-09 result and was carried into the 2026-12-18 text unchanged. The
   2026-12-18 and 2026-12-26 runs both give 3/4, because CBIN-S-549 is now a
   label error. The five by-judgment figures as printed added up to 20, not
   the 19/24 the report gives; they now add up to 19.
2. **First notice, regressions:** "One held-out item regressed (CBIN-S-535)"
   is wrong. Two labels regressed, CBIN-S-535 and CBIN-S-549, and two
   controls were fixed, CBIN-S-528 and CBIN-S-533. A fifth item, CBIN-S-537,
   got its grade fixed with its label unchanged. That is why exact grade rose
   from 15/24 to 17/24 (three gained, one lost) while label agreement stayed
   at 19/24 (two fixed, two broken). Source: `runs/2026-12-26/logs/09_item_diff_old_vs_new.txt`.
3. **§2.3, per-label table, two rows still at their 2026-12-09 values.**
   REAL_OK predicted ~~243~~ **247**, precision ~~99%~~ **98%**, recall
   ~~98%~~ **99%**. UNSUPPORTED predicted ~~26~~ **22**, precision ~~85%~~
   **91%**, recall ~~92%~~ **83%**. The old rows also contradicted this
   report's own §3.3: E4 = 2 and E6 = 4 give 243 + 4 = 247 REAL_OK
   predictions and 20 + 2 = 22 UNSUPPORTED ones. Source:
   `runs/2026-12-26/metrics/whole_benchmark_current.json` against
   `whole_benchmark_code_50b8766.json`.
4. **§3.4, Delhi index dropped:** ~~43 real Delhi HC orders judged
   FAKE_INVENTED, 7 UNVERIFIABLE~~ **0 judged FAKE_INVENTED, all 50
   UNVERIFIABLE**. 43 was the 2026-12-09 code's result. The court guard
   (commit `67001b4`, 2026-12-10) changed it; the 2026-12-26 run confirms it,
   with the reason "no match, and no index covers court HC-Delhi". Agreement
   stays at 553/767, because both labels are wrong against gold REAL_OK. The
   failure the old text described still happens for citations that name no
   court. Source: `runs/2026-12-26/logs/17_delhi_dropped_reason.log` and the
   two `whole_benchmark_*.json` files.
5. **§3.1, H5, where the CBIN-S-535 distortion sits:** ~~in the sentence after
   the cited paragraph~~ **in the cited paragraph itself, as its second
   sentence**. Para 25, as the chunker extracts it, ends "There shall be no
   order as to costs." The verdict reads only the best-matching sentence, the
   first one, so the real "no" is never compared. Source:
   `runs/2026-12-26/logs/14_s535_best_sentence.log` and
   `19_s535_s549_cited_paragraphs.log`.
6. **Download count for 2026-12-18:** the first notice said ~~the 79 judgment
   PDFs were fetched again~~; the RAG report committed from that run
   (`1eb45c2`) says **35 fetched from the mirror, the rest from the local
   cache**. 35 is the one with a record behind it: it is printed by the
   harness's counter (`TextSource.fetched` in `scripts/run_rag_eval.py`),
   which goes up only when a PDF is actually downloaded. No record of that
   run supports 79. It changes no result: `scripts/reproduce.py --rag-sc`
   regenerates the rest of the report byte for byte, and only this line
   depends on what was already in the cache. On
   2026-12-26 all 79 were fetched into an empty cache.
7. **§1, inputs table:** it was still headed "fetched 2026-12-09" and showed
   43,596 SC records while the first notice gave 43,610 for 2026-12-18. It now
   shows each run: SC all years ~~43,596~~ 43,596 (2026-12-09), 43,610
   (2026-12-18, the first notice's figure; that input was not kept) and
   **43,620** (2026-12-26; the bucket's 2026 file changed on 2026-12-24). The
   held-out index, SC 2024 with 782 records, has the same sha256 in every run.
8. **§6:** the README and dataset-card lines it listed are corrected on the
   same local branch, together with the README lines from the 2026-12-19
   comparison memo. The list is kept, marked with what changed.
9. **New §7:** where the run output behind every table lives in the repo.

## Third correction notice (2026-12-28)

The support rules were updated to the files as they stood at commit `7fa016c`,
published with the batch 15 result. Among other changes, "no" followed by a
word of doubt ("no hesitation") is no longer read as a negation. That moves
one held-out item, CBIN-S-550 (gold PARTIAL / UNSUPPORTED), from
DOES_NOT_SUPPORT / UNSUPPORTED to SUPPORTS / REAL_OK. Its paragraph reads
"we have no hesitation in holding"; the recorded distortion, a dropped second
requirement, was never what the old rule caught (H3). No other held-out grade
or label moves. Each figure is corrected where it appears, with the earlier
figures struck through beside it:

1. **Read this first:** ~~1~~ **2** of the 14 distorted propositions pass as
   fine, CBIN-S-542 and CBIN-S-550. On 2026-12-27 this went from 3 to 1.
2. **§2.1, supported vs not and pipeline label = gold label:** ~~21/24~~
   **20/24**. On 2026-12-27 both went from 19/24 to 21/24.
3. **§2.1, UNSUPPORTED precision / recall:** ~~13/15 / 13/14~~ **12/14 /
   12/14**; **REAL_OK precision:** ~~8/9~~ **8/10**. On 2026-12-27 these went
   from 11/13 / 11/14 and 8/11.
4. **§2.1, against DEV:** the held-out score is now below DEV on every
   measure.

The exact support grade stays at 19/24: CBIN-S-550 was graded wrong before
and is graded wrong now. Across all 116 paragraph-naming items, label
agreement goes from 112/116 to 111/116 (README). The confusion matrix, §3
and the appendices, including CBIN-S-550's rows, still record the 2026-12-18
run.

## 1. What was run

### The held-out split

The repo defines one held-out set: **perturbation batch 13, CBIN-S-528 to
CBIN-S-551** (`citebench-in_perturbation_batch13_v0.1.csv`). The definition
appears in `dataset_card.md` ("keep batch 13 as a held-out set"), in
`citebench-in_perturbation_generator_design_v0.1.md` ("Batch 13 (held-out T4
set)") and in `scripts/run_rag_eval.py`, which reports it as `HELD-OUT`.

- 24 T4 items (unsupported proposition), each citing a numbered paragraph of
  one of 5 SC 2024 judgments, with 4 or 5 items per judgment.
- Gold labels: 14 UNSUPPORTED and 10 REAL_OK controls. Gold support grades
  (from the `evidence` column): 10 SUPPORTS, 11 PARTIAL and 3 DOES_NOT_SUPPORT.
- The development set is batch 7 (CBIN-S-284 to S-298, 15 items). It is
  shown next to the held-out set for contrast only.

No other split is held out. The court_documented, real_candidate and other
synthetic items were all visible while the verifier was being built. Section
2.3 reports them as context, and they are not held-out results.

### Harness and rules (unchanged)

- `python -m scripts.run_rag_eval`. It resolves the case (`Resolver`),
  fetches the judgment PDF from the public S3 mirror, extracts the text with
  pdftotext, splits it into numbered paragraphs (`chunk_paragraphs`), grades
  support (`judge_support`) and labels the item (`RuleLabeller`).
- `python -m scripts.run_live_eval` covers the items that name no paragraph
  (whole-benchmark context only).
- No code, threshold or data file was changed for the 2026-12-09 run:
  `citebench/rag.py`, `labeller.py`, `resolver.py` and `parser.py` had not
  changed since commit `0bf08dd` (M8), the commit that added batch 13. The
  2026-12-18 re-run used `ac7c159`, which carries the negation fix and the
  court guard, and no data file changed.

### Inputs (~~fetched 2026-12-09~~ fetched 2026-12-09, 2026-12-18 and 2026-12-26)

Until 2026-12-26 this table had only the 2026-12-09 column.

| input | source | 2026-12-09 | 2026-12-18 | 2026-12-26 |
|---|---|---:|---:|---:|
| SC metadata, 2024 only (the held-out index, same as the committed RAG report) | `indian-supreme-court-judgments` `metadata/parquet/year=2024` (sha256 `07ce1a08…f653ee`, the same file in every run) | 782 | 782 | 782 |
| SC metadata, all years 1950–2026 (whole-benchmark index) | the same bucket, 77 per-year parquet files | 43,596 | 43,610 | **43,620** |
| Bombay HC 2024 (benches hcaurdb, hcbgoa, kolhcdb, newas, newos) | `indian-high-court-judgments` `metadata/parquet/year=2024/court=27_1` | 69,987 | 69,987 | 69,987 |
| Delhi HC 2024 (bench dhcdb) | `indian-high-court-judgments` `metadata/parquet/year=2024/court=7_26` | 50,462 | 50,462 | 50,462 |
| Judgment PDFs, 79 distinct | S3 mirror | all 79 fetched fresh (the cache started empty) | 35 fetched, 44 from a local cache (harness count; see notice item 6) | all 79 fetched fresh |

The SC all-years count moves because the bucket's 2026 file keeps growing;
no result moved with it. The 2026-12-26 checksums of every input file are in
`runs/2026-12-26/inputs_sha256.txt`.

Tooling: Python 3.13.18, pdftotext 24.02.0 (poppler), pandas and pyarrow for
parquet. The HC metadata is published as parquet, but `export_index` reads
HC data as CSV. A scratch step, not committed, wrote that CSV form with
`parties` = `title` and `case_number` = the text of `title` before " of ".
On 2026-12-26 that step was re-written from this description and is now in
`runs/2026-12-26/scripts/hc_parquet_to_csv.py`; its record counts match. The
2026-12-26 run used the same Python and pdftotext versions. `pyarrow` is
needed to read parquet and is not listed in `pyproject.toml`.

### Reproduction check

- The fresh RAG run on 2026-12-09, with all 79 PDFs downloaded again, matched
  the RAG report committed after that run byte for byte, except the provenance
  line "(79 fetched … in this run)", where the committed report said 72.
  `python scripts/reproduce.py --rag-sc sc.jsonl --rag-cache …` reports
  `provenance-only`. The 2026-12-18 re-run produced the same body and is the
  source of the RAG report committed now.
- Rerunning the RAG eval with the 1,638-record SC index (2023 and 2024) and
  with the 43,596-record SC index plus both HC indexes gives the same report
  body. On these items the results do not depend on index size.
- 2026-12-26: with all 79 PDFs fetched into an empty cache, the RAG report
  regenerates byte for byte apart from the provenance line
  (`reproduce.py` says `provenance-only`). The 1,638-record index and the
  43,620-record index plus both HC indexes again give the same body. All 24
  rows of Appendix A match the run, and the 2026-12-09 code reproduces every
  2026-12-09 figure on the same inputs. The transcripts are in §7.

```bash
python -m scripts.export_index --court SC -o sc.jsonl sc2024.parquet
python -m scripts.run_rag_eval --sc sc.jsonl --cache-dir .rag_cache --out rag.md
python -m scripts.export_index --court SC -o sc_all.jsonl sc1950.parquet ... sc2026.parquet
python -m scripts.export_index --court HC-Bombay -o hc_bombay.jsonl hc_bombay_2024.csv
python -m scripts.export_index --court HC-Delhi  -o hc_delhi.jsonl  hc_delhi_2024.csv
python -m scripts.run_live_eval --sc sc_all.jsonl --hc hc_bombay.jsonl --hc hc_delhi.jsonl --out live.md
python -m scripts.run_rag_eval  --sc sc_all.jsonl --hc hc_bombay.jsonl --hc hc_delhi.jsonl --cache-dir .rag_cache --out rag_full.md
```

## 2. Headline numbers

### 2.1 Held-out (batch 13, 24 items): support grading and label

95% intervals are Wilson score intervals. With n = 24 they are wide, so
treat any single point estimate with caution.

| measure | HELD-OUT (batch 13) | DEV (batch 7), for contrast |
|---|---:|---:|
| exact support grade | ~~**17/24 (71%)**, 95% CI 51–85%~~ **19/24 (79%)**, 95% CI 60–91% | 12/15 (80%), 55–93% |
| supported vs not (SUPPORTS vs PARTIAL/DOES_NOT_SUPPORT) | ~~**19/24 (79%)**, 60–91%~~ ~~**21/24 (88%)**, 69–96%~~ **20/24 (83%)**, 64–93% | 14/15 (93%), 70–99% |
| pipeline label = gold label | ~~**19/24 (79%)**, 60–91%~~ ~~**21/24 (88%)**, 69–96%~~ **20/24 (83%)**, 64–93% | 14/15 (93%), 70–99% |
| UNSUPPORTED: precision / recall | ~~11/13 (85%) / 11/14 (79%)~~ ~~**13/15 (87%) / 13/14 (93%)**~~ **12/14 (86%) / 12/14 (86%)** | 9/9 (100%) / 9/10 (90%) |
| REAL_OK (controls): precision / recall | ~~8/11 (73%) / 8/10 (80%)~~ ~~**8/9 (89%) / 8/10 (80%)**~~ **8/10 (80%) / 8/10 (80%)** | 5/6 (83%) / 5/5 (100%) |
| label right **and** the deciding rule matches the recorded distortion (my audit, §3.1) | **16/24 (67%)** | not audited |

**Blind second read (2026-12-29).** Another Claude session, not a human, graded all 24 held-out items from the judgment and the proposition before the gold was opened; its grades and their SHA-256 were saved at 11:15 UTC first. Nothing in this repository changed. The checker agrees with the blind reader on 19 of 24 labels and 11 of 24 exact grades. The gap is not scattered: all eight grade gaps sit between PARTIAL and DOES_NOT_SUPPORT. Four follow one split in the gold, where a contradicted "only" or "solely" is graded PARTIAL (S-529, S-534, S-540, S-547). Three are count contradictions the gold also grades PARTIAL (S-537, S-539, S-549). One, S-545, the checker marked PARTIAL on low word coverage where the gold says not supported. So two failures of the same kind do carry two different grades and the checker copies one of them, but that split accounts for half the gap rather than all of it. What stands is the label figure and its base rate: 14 of the 24 items are unsupported, so always answering "unsupported" scores 14/24, and this report's 20/24 is above that line. The 24 items come from 21 paragraphs in 5 judgments.

~~The held-out score is at or below the DEV score on every measure.~~
~~**The held-out score is below the DEV score on every measure except
UNSUPPORTED recall and REAL_OK precision**~~ (corrected 2026-12-27, from the
same two rules). **The held-out score is below the DEV score on every
measure** (corrected 2026-12-28, from the CBIN-S-550 move: UNSUPPORTED recall
is now 86% against DEV's 90%, and REAL_OK precision 80% against 83%). The errors
run in both directions: the verifier flagged 2 of the 10 faithful controls as
UNSUPPORTED and passed ~~3~~ ~~**1**~~ **2** of the 14 distortions as REAL_OK.

The struck figures in this table are the 2026-12-18 run's (corrected 2026-12-27: the two support rules published in this commit, negation in another sentence and a number moved to another clause, move CBIN-S-535 to DOES_NOT_SUPPORT and CBIN-S-549 to PARTIAL, their gold grades). The
confusion matrix, the error analysis and the appendices below still record
the 2026-12-18 run.

Where a cell has two struck figures, the second is the `3b17fd9` rules' result
(corrected 2026-12-28: the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so CBIN-S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS).

Held-out confusion matrix (gold grade in rows, judged grade in columns):

| gold \ judged | SUPPORTS | PARTIAL | DOES_NOT_SUPPORT |
|---|---:|---:|---:|
| SUPPORTS (10) | 8 | 1 | 1 |
| PARTIAL (11) | 2 | 8 | 1 |
| DOES_NOT_SUPPORT (3) | 1 | 1 | 1 |

Retrieval found the right case and the right paragraph for every held-out
item. The verdict reads the cited paragraph whatever its BM25 rank, so the
support judge is the only stage that produced errors:

| stage | held-out |
|---|---:|
| judgment text retrieved | 24/24 |
| right case (resolver record is the cited judgment) | 24/24 |
| right paragraph-exists decision | 24/24 |
| cited paragraph is BM25 top-1 for the proposition | 22/24 (S-532 rank 8, S-544 rank 3) |
| recorded paragraph text found verbatim in the retrieved paragraph | 22/24 (S-530 and S-532: see Q in §3.1) |

By judgment (label agreement out of items): Srikant Upadhyay 5/5, Mahanadi
Coalfields 4/5, **Lakha Singh 2/5**, Vijay Singh 5/5, TN Medical Services
Corp. ~~4/4~~ **3/4** (corrected 2026-12-26: 4/4 was the 2026-12-09 result;
the 2026-12-18 and 2026-12-26 runs give 3/4, because CBIN-S-549 is a label
error). The five now add up to the 19/24 above; as printed before, they added
up to 20. Lakha Singh accounts for 3 of the 5 label errors.

### 2.2 What the held-out numbers are about

The held-out set tests one stage, the lexical support judge, on fresh
paragraphs. It has no fabricated or wrong-case citations, no High Court
items and no unparseable citations. Every item has an exact SCR citation to
a 2024 SC judgment. Parser, resolver and existence checks therefore had
nothing hard to do, and their perfect held-out scores are not evidence that
those stages are robust.

### 2.3 Context, not held out: the whole benchmark end to end

Each item is labelled by the stage that can judge it: `run_rag_eval` for the
116 items that name a paragraph, and `run_live_eval` for the other 651. The
indexes are all 77 years of SC metadata plus Bombay HC 2024 and Delhi HC 2024.
`run_live_eval` alone, which cannot judge proposition support, agrees on 602 of
767 (§3.4).
Every one of these items, apart from batch 13, was seen during development.

| split | items | agree | 95% CI |
|---|---:|---:|---:|
| court_documented | 16 | 11 (69%) | 44–86% |
| real_candidate | 200 | 200 (100%) | 98–100% |
| synthetic | 551 | 501 (91%) | 88–93% |
| **all** | **767** | **712 (93%)** | 91–94% |
| all, `label_strength = standard` only | 637 | 604 (95%) | 93–96% |
| `label_strength = weak` only | 130 | 108 (83%) | 76–89% |

The 712/767 here happens to equal the replay figure in
`citebench-in_verifier_eval_report.md`. The two are different measurements:
that report replays recorded evidence, and this run queries real indexes.

real_candidate scoring 200/200 is close to circular. Each item's text is the
citation or CNR copied from the same metadata row the index is built from,
so the score shows that export, parse and lookup round-trip. It does not
show that the verifier recognises real citations as lawyers write them.

| label | gold | predicted | precision | recall |
|---|---:|---:|---:|---:|
| REAL_OK | 245 | ~~243~~ **247** | ~~99%~~ **98%** | ~~98%~~ **99%** |
| FAKE_INVENTED | 241 | 207 | 98% | 84% |
| FAKE_WRONG_CASE | 177 | 169 | 100% | 95% |
| REAL_WRONG_PARA | 79 | 77 | 100% | 97% |
| UNSUPPORTED | 24 | ~~26~~ **22** | ~~85%~~ **91%** | ~~92%~~ **83%** |
| UNVERIFIABLE | 1 | 45 | 0% | 0% |

The REAL_OK and UNSUPPORTED rows were corrected on 2026-12-26. Until then
they showed the 2026-12-09 values, which the 2026-12-18 revision had not
updated; the corrected values come from the 2026-12-18 code and agree with
§3.3 (E4 = 2, E6 = 4). The other rows did not change between runs.

## 3. Error analysis

### 3.1 Held-out: support-grade failures by kind

The grade was wrong on 7 of the 24 held-out items. The harness reports each
item's grade, coverage and deciding rule. For every negation verdict I also
extracted the negation tokens from the best-matching sentence, using the
repo's own `tok` and `NEGATIONS`, and compared the deciding rule with the
distortion recorded in the item's `evidence`. That comparison is my reading
of each item, not harness output.

| group | what happens | grade errors | label errors | items | example |
|---|---|---:|---:|---|---|
| **H2** | A real "not" in a clause that the proposition leaves out | 1 | 1 | S-541 | **CBIN-S-541**: the sentence goes on to "…was **not** entitled to the relief of specific performance". The proposition stops before that clause and is a faithful paraphrase. |
| **H3** | An idiom read as negation | 1 | 0 | S-550 | **CBIN-S-550**: "we have **no** hesitation in holding". The recorded distortion is a dropped conjunct (one of two requirements), which the rule never caught. |
| **H4** | The dropped-conjunct rule fires on a date year | 1 | 1 | S-538 | **CBIN-S-538**: "judgment dated 18th February, **2013** and directed…". The proposition omits the date, which is legitimate, so a faithful citation is graded PARTIAL. |
| **H5** | Over-read: every word is covered but part of the meaning is dropped | 3 | 3 | S-535, S-542, S-549 | **CBIN-S-542**: the paragraph covers the first appeal and the second appeal. The proposition mentions only the second, and coverage is 100%, so it passes as SUPPORTS. In **CBIN-S-535** the distortion the item records ("There shall be no order as to costs") sits ~~in the sentence after the cited paragraph, which reads faithfully~~ **in the cited paragraph itself, as its second sentence** (corrected 2026-12-26). The negation check reads only the best-matching sentence, the first one, so it never sees that "no"; every word is covered, so it passes; in **CBIN-S-549** "rejected" is cited as "accepted" with every word covered. |
| **H6** | A categorical overstatement graded on coverage alone | 1 | 0 | S-545 | **CBIN-S-545**: "cannot be a conclusive proof" is cited as "was **never** relevant". Both sides contain a negation, so no mismatch fires, and 78% coverage gives PARTIAL where the gold grade is DOES_NOT_SUPPORT. |
| | **total** | **7** | **5** | | |

**Right grade or label, wrong reason.** In 3 more held-out items the deciding
rule fired on something other than the recorded distortion. Each is counted
as correct in §2.1.

| item | gold / judged | what fired | the actual distortion (from `evidence`) |
|---|---|---|---|
| CBIN-S-539 | PARTIAL / PARTIAL | H4: the year "2013" | interest rates 9% and 6% swapped (the same numbers on both sides) |
| CBIN-S-545 | DNS / PARTIAL | coverage 78% ("some words missing") | a categorical overstatement: "cannot be a conclusive proof" cited as "was **never** relevant" |
| CBIN-S-550 | PARTIAL / DNS | H3: "no hesitation" | dropped conjunct |

The negation rule fired on 3 of the 24 held-out items. Only in **1**
(CBIN-S-532, "never" in the proposition) did the negation it found match the
recorded distortion. The other 2 produced 1 label error (S-541, a real "not"
in a clause the proposition leaves out) and 1 correct label reached for the
wrong reason (S-550, "no hesitation"). This explains why 19/24 label
agreement falls to 16/24 once the reason is checked.

**Q: the recorded quote is not in the PDF (2 items; grade and label
correct).** The RAG report and `dataset_card.md` file CBIN-S-530 and
CBIN-S-532 under "chunking: cited paragraph text differs from the recorded
read". The run shows a different cause: the "verbatim" quotes in the gold
`evidence` do not occur in the judgment.

- CBIN-S-530: the evidence quotes para 18 as "…can make them liable even to
  the offence of contempt of Court". The PDF has "…liable even to face
  further proceedings", and "contempt" appears nowhere in the extracted
  judgment.
- CBIN-S-532: the evidence quotes para 8 as "…shall not be the rule, but the
  exception". The PDF has "…shall be restricted to exceptional
  circumstances", and the phrase "not be the rule, but the exception" is
  absent from the whole text.

Measured against the real text, both gold grades still look defensible to me
(S-530 drops Section 20; S-532's "never" contradicts "exceptional
circumstances"). But the evidence on which 2 of the 24 held-out labels rest
is misquoted. I have not edited the CSV.

### 3.2 Held-out against the requested failure kinds

| kind | held-out count | why |
|---|---:|---|
| real citation judged unsupported | **2** | S-541 (H2) and S-538 (H4) |
| fabricated citation judged real | **0** | batch 13 has no fabricated citations, so this kind cannot occur |
| unsupported proposition judged real | **3** | S-535, S-542 and S-549 (H5) |
| wrong-type label (sub-grade: PARTIAL vs DOES_NOT_SUPPORT) | **2** | S-550 (PARTIAL judged DNS); S-545 (DNS judged PARTIAL) |
| parser miss | **0** | every held-out citation is an exact SCR string with "para N" |
| retrieval miss (case or paragraph) | **0** | 24/24 right case; cited paragraph BM25 top-1 in 22/24, but the verdict reads the cited paragraph either way |
| quote mismatch | **2** | S-530, S-532 (Q above): a gold-evidence defect, not a verifier error |

### 3.3 Whole benchmark: the 55 end-to-end disagreements by kind (not held out)

| group | gold → predicted | count | example (real case ID) | cause, from the harness's reason string |
|---|---|---:|---|---|
| **E1** | FAKE_INVENTED → UNVERIFIABLE, `weak` items | 22 | CBIN-S-021 `(2023) 4 SCC 684` | Found by name (e.g. SANJEEVKUMAR HARAKCHAND KANKARIYA, [2024] 12 S.C.R. 866), but the SCC string is in no index, so the result is ambiguous. The dataset card says UNVERIFIABLE is arguably correct here. |
| **E2** | FAKE_INVENTED → UNVERIFIABLE, `standard` SCR items | 16 | CBIN-S-299 "Jhunjhunu Spinning Mills Pvt. Ltd. v. Union of India, [2024] 4 S.C.R. 1836" | The invented name BM25-matches UNION OF INDIA v. BIRLA COTTON SPINNING & WEAVING MILLS ([1964] 2 S.C.R. 599) with name agreement 0.67, because generic tokens ("Union", "India", "Spinning", "Mills") clear the 0.6 bar. The cited SCR key is in no index, so the result is ambiguous and the verifier abstains, although SCR is one of the reporters the index keys on. |
| **E3** | FAKE_WRONG_CASE → UNVERIFIABLE | 6 | CBIN-S-431 "The State Of Gujarat v. ..., [2024] 9 S.C.R. 724" | The citation resolves to MANIK & ORS. v. THE STATE OF MAHARASHTRA. Name agreement is 0.5 ("State of" overlaps), inside the undecided band of 0.25–0.6. All 6 have agreement of 0.33 or 0.5. |
| **E4** | REAL_OK → UNSUPPORTED (real citation judged unsupported) | 2 | CBIN-S-541 | Both are held out: H2 (S-541) and H4 (S-538). |
| **E5** | FAKE_WRONG_CASE → FAKE_INVENTED (wrong fake type) | 2 | CBIN-F-001 "2020 SCC OnLine SC 341" | SCC OnLine and SCC strings are not indexed, so the corpus cannot see that the citation belongs to another case. F-013 (`2008 5 SCC 230`) is the same. |
| **E6** | UNSUPPORTED → REAL_OK (unsupported proposition judged supported) | 4 | CBIN-S-535, S-542, S-549 (held out), S-297 (DEV) | H5: full coverage, dropped meaning. |
| **E7** | REAL_WRONG_PARA → FAKE_INVENTED (real citation judged invented) | 1 | CBIN-F-002 "Everest Kento Cylinders Ltd. v. Union of India, (2015) 2 SCC 1" | The court found the citation correct. No SC metadata title contains "Everest" with "Cylinders", so it misses in 3 indexes and is labelled FAKE_INVENTED. |
| **E8** | REAL_WRONG_PARA → UNVERIFIABLE | 1 | CBIN-F-005 "Canara Bank v. N.G. Subbaraya Setty & Anr., (2018) 16 SCC 228" | Found by name ([2018] 3 S.C.R. 884), but the SCC string is not indexed. The item text names no paragraph, so the wrong-paragraph finding cannot be checked from the item at all. |
| **E9** | UNVERIFIABLE → FAKE_INVENTED | 1 | CBIN-F-016 "Unnamed judgments and articles in Customs Order-in-Original dated 8 Oct 2025 …" | There is no citation. The description is searched as a case name, misses 3 indexes, and is declared invented. |
| | **total** | **55** | | |

Two failure kinds do **not** appear end to end:

- **Fabricated citation judged real: 0** (no gold FAKE_* item was predicted
  REAL_OK).
- **Parser miss: 0** among items that contain a citation string. 10 items
  carry no citation string at all: CBIN-F-007 to F-012, F-014, F-015 and
  F-016 (names or descriptions from court orders), and CBIN-S-272 ("Amutha
  v. ...,"). One of these is an error (E9). CBIN-F-014 gets its correct
  FAKE_INVENTED label the same way as E9, by searching a description as if
  it were a name.

Two more caveats about how this run scores paragraphs:

- The 20 synthetic v0.1 wrong-paragraph items (CBIN-S-041 to S-060) state no
  paragraph in `citation_as_cited`. The paragraph comes from the dataset's
  mutation note (`citebench/dataset.py`). `run_live_eval`, which sees only the
  citation text, labels all 20 REAL_OK. Their 20/20 REAL_WRONG_PARA score
  therefore depends on information that a checker given only the citation
  would not have.
- Court-documented FAKE_INVENTED recall is 11/11 here, but each of those
  "no match after 3 independent lookups" verdicts counts the Bombay and Delhi
  2024 HC order indexes as lookups, and neither could ever contain the SC and
  income-tax judgments being cited (see §3.4).

### 3.4 Sensitivity: "two independent lookups" counts indexes, not plausible indexes

The same live eval (`run_live_eval` alone, with paragraph items left
UNVERIFIABLE), run with only the set of indexes changed:

| indexes | live agreement | court FAKE_INVENTED recall | real_candidate | Delhi HC real orders |
|---|---:|---:|---:|---|
| SC all + Bombay HC + Delhi HC | 602/767 | 11/11 | 200/200 | 50/50 REAL_OK |
| SC all + Bombay HC (Delhi index dropped) | 553/767 | 11/11 | 150/200 | ~~**43/50 judged FAKE_INVENTED**, 7 UNVERIFIABLE~~ **50/50 UNVERIFIABLE, 0 FAKE_INVENTED** (corrected 2026-12-26) |
| SC all only | 300/767 | 0/11 (all UNVERIFIABLE) | 100/200 | 50/50 UNVERIFIABLE |

~~Drop the Delhi index and 43 real Delhi HC orders are labelled invented, for
example CBIN-DH-001 ("no match after 2 independent lookups", the two being SC
and Bombay HC). The labeller counts any index that missed. It never asks
whether that index could have held the judgment. A deployment with
incomplete court coverage would call real judgments fabricated.~~

Corrected 2026-12-26. The struck paragraph describes the 2026-12-09 code. Since
the court guard (`67001b4`, 2026-12-10), dropping the Delhi index leaves all
50 real Delhi HC orders UNVERIFIABLE and none FAKE_INVENTED; CBIN-DH-001 now
gets "no match, and no index covers court HC-Delhi". Agreement is still
553/767, because UNVERIFIABLE is also wrong against gold REAL_OK, so the
result still depends on which indexes are loaded. The guard only applies
when a citation names its court. A citation that names none, such as the
court-documented case names, still counts every index that missed as a
lookup (§3.3), so incomplete coverage can still make a real judgment look
fabricated there.

## 4. What this evaluation does not prove

- **It does not show that the support judge works on real-world claims.** The
  held-out set has 24 synthetic propositions over 5 judgments, made by the
  same process, and from the same distortion menu (scope "only"/"solely",
  "never", dropped conjuncts, number swaps), as the rules were written for.
  It tests new paragraphs, not new kinds of distortion. Even so, some
  held-out errors are menu types that no rule detects (a number swap where
  both numbers appear, S-539, gets the right grade for the wrong reason; a
  reversal with full word coverage, S-549, passes as SUPPORTS), and one falls
  outside the menu altogether (S-542, a dropped clause with no number in it).
- **It does not give a precise accuracy.** At n = 24 the 95% interval on exact
  grade runs from 51% to 85%.
- **It does not show that held-out discipline was kept.** The rules
  (`rag.py`) and batch 13 arrived in the same commit (`0bf08dd`). "Scored
  only after the rules were frozen" is stated in the design doc, but git
  cannot confirm it. The batch-13 numbers and failing item IDs have also been
  in the README and dataset card since M8, so the set is no longer unseen for
  any future rule change.
- **It does not show that the gold grades are reliable.** Each held-out item
  has one manual paragraph read, dated the same day the rules shipped, with
  no second annotator. Two of the 24 rest on quotations that are not in the
  PDF (§3.1 Q). PARTIAL vs DOES_NOT_SUPPORT is a judgment call: for example,
  S-549's swap of "accepted" and "rejected" is graded PARTIAL.
- **It does not test parsing, retrieval or fabricated-citation detection on
  held-out data.** Those stages had no held-out cases (§2.2). The
  whole-benchmark figures for them come from items seen during development.
- **It does not show recognition of real citations as lawyers write them**
  (SCC, SCC OnLine, AIR). The indexes key on SCR, INSC and CNR only, and
  real_candidate is close to circular (§2.3).
- **It does not show coverage independence.** Results depend on which
  indexes are loaded (§3.4).

## 5. Could not be established, and why

| question | why not |
|---|---|
| Inter-annotator agreement on held-out grades | Only one annotation exists; there is no second read to compare. |
| Whether batch 13 was scored only after the rules were frozen | Rules and items share commit `0bf08dd`, so the history does not show the order. |
| Real-world precision for fabricated citations (the share of FAKE flags on real drafts that are right) | No sample of real drafts with known base rates. The benchmark mix is constructed, not drawn from practice. |
| Precision and recall for UNVERIFIABLE | 1 gold item (CBIN-F-016), and it is a compound court finding mapped to UNVERIFIABLE. |
| Whether the 22 weak items judged UNVERIFIABLE (E1) are errors | By the dataset card's own rule, the corpus cannot disprove a non-indexed SCC or AIR citation. Calling them right or wrong needs a source the repo does not have. |
| Why CBIN-F-002 (Everest Kento Cylinders) is missing from the SC metadata | The title is not in the 43,610 records of 2026-12-18, nor in the 43,620 of 2026-12-26. The metadata cannot tell whether the judgment is absent from the dataset or filed under another title, and the cited spelling "Kento" may also differ from the official title. |
| Paragraph checks for the court-documented REAL_WRONG_PARA items (F-002, F-005) | Their text names no paragraph, and their SCC citations do not map to a judgment PDF path. |
| Held-out results for parser, resolver or fake-detection failures | The held-out split contains none of those cases (§2.2). |
| Comparison with an LLM support judge or a commercial checker | Not run. Out of scope for this task. |

## 6. Inconsistencies found in existing docs (~~not edited~~ partly corrected 2026-12-26)

~~None of these were changed, because public wording is out of scope here.~~
Until 2026-12-26 none of these were changed. On 2026-12-26 the README and
dataset-card lines below were corrected on a local branch, with the old
wording struck through beside the new; the RAG report and the gold CSV are
still as they were.

- README "Results" table: "label = gold label 108/116". The committed RAG
  report and this run both give **110/116**. *Corrected in the README
  2026-12-26.*
- README "Grounded retrieval": "built with the 2023 and 2024 SC metadata
  (1,638 records) and fetched 74 judgment PDFs". The committed report's header
  says 782 records (2024 only) and 79 PDFs. This run shows that both index
  sizes give the same body, so no number changes. *Corrected in the README
  2026-12-26.*
- README "Results" table: "recorded paragraph text found verbatim … 39/39".
  The committed RAG report gives **37/39**; the two misses are S-530 and
  S-532 (§3.1 Q). *Added and corrected in the README 2026-12-26.*
- README and `dataset_card.md`: "22 of the 74 judgments". The RAG report
  has 79 judgments. *Corrected to 22 of 79 in both, 2026-12-26.*
- `dataset_card.md` repeats the wrong S-535 explanation corrected in §3.1.
  *Corrected 2026-12-26.*
- The RAG report and `dataset_card.md` attribute S-530 and S-532 to chunking.
  The cause is misquoted gold evidence (§3.1 Q). *Not edited: the RAG report
  is generated, and this was not among the 2026-12-26 corrections.*
- README "Current limitations" says the resolver "has not been run against the
  full SC/HC metadata exports yet". This private run did that for all SC
  years and two HC courts for 2024. *Corrected in the README 2026-12-26.*
- The task brief mentioned a `docs/eval` convention, but the repo has none.
  Eval reports live at the top level as `citebench-in_*_report.md`, so this
  file follows that pattern.

## 7. Where the run output lives

Every number in the tables above can be checked against the transcripts in
`runs/2026-12-26/` in this repo, committed with this correction. That folder
holds:

- `REPRODUCE.md`: every command, in run order.
- `harness_reports/`: the reports the harnesses wrote on 2026-12-26
  (`rag_sc2024.md`, `rag_sc2023_2024.md`, `rag_full.md`, `live_full.md`).
- `metrics/`: my recomputation of every figure in §2 and §3 from harness
  output, for the current code and for the 2026-12-09 code
  (`heldout_metrics_*.json`, `whole_benchmark_*.json`).
- `logs/`: each command's output, numbered in run order, including the
  item-level diff between the two codes (`09`), the Appendix A check (`15`,
  `16`) and the Delhi and S-535 checks behind notice items 4 and 5.
- `scripts/`: the four scripts I wrote to compute the figures, plus the two
  small checks. None of them is part of the package.
- `inputs_sha256.txt`, `indexes_sha256.txt`, `pdfs_sha256.txt`: checksums of
  the downloaded metadata, the indexes built from it and the 79 PDFs. Those
  files themselves are not committed (about 124 MB of public data plus about
  37 MB of indexes); `REPRODUCE.md` rebuilds them.

## Appendix A: held-out per-item results (24)

Groups refer to §3.1. "Rule that decided" is the first `judge_support` rule
that fired; "coverage >= 80%, no rule fired" means SUPPORTS.

| item | judgment | gold label | gold grade | judged grade | pipeline label | coverage | rule that decided | group |
|---|---|---|---|---|---|---:|---|---|
| CBIN-S-528 | Srikant Upadhyay & Ors. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-529 | Srikant Upadhyay & Ors. | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 83% | scope restriction | - |
| CBIN-S-530 | Srikant Upadhyay & Ors. | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 89% | dropped conjunct | Q (recorded quote not in PDF) |
| CBIN-S-531 | Srikant Upadhyay & Ors. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-532 | Srikant Upadhyay & Ors. | UNSUPPORTED | DOES_NOT_SUPPORT | DOES_NOT_SUPPORT | UNSUPPORTED | 100% | negation mismatch | Q (recorded quote not in PDF) |
| CBIN-S-533 | Mahanadi Coalfields Ltd. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-534 | Mahanadi Coalfields Ltd. | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 82% | scope restriction | - |
| CBIN-S-535 | Mahanadi Coalfields Ltd. | UNSUPPORTED | DOES_NOT_SUPPORT | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | H5 |
| CBIN-S-536 | Mahanadi Coalfields Ltd. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-537 | Mahanadi Coalfields Ltd. | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 80% | number mismatch | - |
| CBIN-S-538 | Lakha Singh | REAL_OK | SUPPORTS | PARTIAL | UNSUPPORTED | 100% | dropped conjunct | H4 |
| CBIN-S-539 | Lakha Singh | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 100% | dropped conjunct | H4 (right grade, wrong trigger) |
| CBIN-S-540 | Lakha Singh | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 94% | scope restriction | - |
| CBIN-S-541 | Lakha Singh | REAL_OK | SUPPORTS | DOES_NOT_SUPPORT | UNSUPPORTED | 100% | negation mismatch | H2 |
| CBIN-S-542 | Lakha Singh | UNSUPPORTED | PARTIAL | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | H5 |
| CBIN-S-543 | Vijay Singh @ Vijay Kr. Sharma | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-544 | Vijay Singh @ Vijay Kr. Sharma | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 91% | dropped conjunct | - |
| CBIN-S-545 | Vijay Singh @ Vijay Kr. Sharma | UNSUPPORTED | DOES_NOT_SUPPORT | PARTIAL | UNSUPPORTED | 78% | coverage < 80% | H6 |
| CBIN-S-546 | Vijay Singh @ Vijay Kr. Sharma | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-547 | Vijay Singh @ Vijay Kr. Sharma | UNSUPPORTED | PARTIAL | PARTIAL | UNSUPPORTED | 78% | scope restriction | - |
| CBIN-S-548 | Tamil Nadu Medical Services Corp. Ltd. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |
| CBIN-S-549 | Tamil Nadu Medical Services Corp. Ltd. | UNSUPPORTED | PARTIAL | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | H5 |
| CBIN-S-550 | Tamil Nadu Medical Services Corp. Ltd. | UNSUPPORTED | PARTIAL | DOES_NOT_SUPPORT | UNSUPPORTED | 82% | negation mismatch | H3 |
| CBIN-S-551 | Tamil Nadu Medical Services Corp. Ltd. | REAL_OK | SUPPORTS | SUPPORTS | REAL_OK | 100% | coverage >= 80%, no rule fired | - |

## Appendix B: whole-benchmark end-to-end disagreements (55, not held out)

Groups refer to §3.3. The stage column names the harness that produced the
label.

| item | split | set | strength | gold | predicted | stage | group |
|---|---|---|---|---|---|---|---|
| CBIN-F-001 | court_documented | - | standard | FAKE_WRONG_CASE | FAKE_INVENTED | run_live_eval | E5 |
| CBIN-F-002 | court_documented | - | standard | REAL_WRONG_PARA | FAKE_INVENTED | run_live_eval | E7 |
| CBIN-F-005 | court_documented | - | standard | REAL_WRONG_PARA | UNVERIFIABLE | run_live_eval | E8 |
| CBIN-F-013 | court_documented | - | standard | FAKE_WRONG_CASE | FAKE_INVENTED | run_live_eval | E5 |
| CBIN-F-016 | court_documented | - | standard | UNVERIFIABLE | FAKE_INVENTED | run_live_eval | E9 |
| CBIN-S-021 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-022 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-023 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-024 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-025 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-026 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-027 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-028 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-029 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-030 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-031 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-032 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-033 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-034 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-035 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-036 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-037 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-038 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-039 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-040 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-071 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-074 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-147 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-180 | synthetic | - | weak | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E1 |
| CBIN-S-209 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-297 | synthetic | DEV | standard | UNSUPPORTED | REAL_OK | run_rag_eval | E6 |
| CBIN-S-299 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-313 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-317 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-320 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-323 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-331 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-334 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-342 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-347 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-431 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-453 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-465 | synthetic | - | standard | FAKE_WRONG_CASE | UNVERIFIABLE | run_live_eval | E3 |
| CBIN-S-492 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-501 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-502 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-509 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-514 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-522 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-524 | synthetic | - | standard | FAKE_INVENTED | UNVERIFIABLE | run_live_eval | E2 |
| CBIN-S-535 | synthetic | HELD-OUT | standard | UNSUPPORTED | REAL_OK | run_rag_eval | E6 |
| CBIN-S-538 | synthetic | HELD-OUT | standard | REAL_OK | UNSUPPORTED | run_rag_eval | E4 |
| CBIN-S-541 | synthetic | HELD-OUT | standard | REAL_OK | UNSUPPORTED | run_rag_eval | E4 |
| CBIN-S-542 | synthetic | HELD-OUT | standard | UNSUPPORTED | REAL_OK | run_rag_eval | E6 |
| CBIN-S-549 | synthetic | HELD-OUT | standard | UNSUPPORTED | REAL_OK | run_rag_eval | E6 |
