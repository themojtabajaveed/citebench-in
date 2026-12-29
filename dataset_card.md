# DRAFT - not yet published

> **DRAFT - not yet published.** This is a draft Hugging Face dataset card for
> CiteBench-IN. It has not been uploaded to Hugging Face or anywhere else. The
> metadata block below is fenced on purpose so it is not read as front matter;
> on publication it moves to the top of the card's `README.md` as YAML front
> matter, and this banner is removed.

```yaml
# Proposed Hugging Face metadata (not active)
pretty_name: CiteBench-IN
license: mit            # labels, CSVs and code; source data is CC-BY-4.0, see "Licensing"
language:
  - en
task_categories:
  - text-classification
tags:
  - legal
  - india
  - citation-verification
  - hallucination
  - retrieval-augmented-generation
size_categories:
  - n<1K
```

# CiteBench-IN

An independent, labelled benchmark of **real, fabricated and wrong Indian case
citations**, with an open reference verifier. Each item is one citation as it
would appear in a legal draft or a judgment (optionally with the paragraph
and the proposition it is cited for), and a gold label saying whether the
citation is real, invented, attached to the wrong case, pointed at a
paragraph that does not exist, or offered for a proposition its paragraph
does not support.

It exists because courts in India have started finding AI-fabricated
citations in filings (the court-documented split below collects 16 of
them), and there was no public, labelled, India-specific set to measure
citation checkers against.

## Size: 767 items (743 + 24 held-out)

The benchmark has **767 items**. 743 is the count before Milestone 8; M8
added perturbation batch 13, **24 held-out T4 items** (CBIN-S-528..S-551)
that were scored only after the entailment rules were frozen. Use 743 for
anything that must be comparable to pre-M8 numbers and the full 767
otherwise; batch 13 should stay out of any rule or prompt tuning.

Batch 15 (30 held-out T4 items, CBIN-S-582..S-611) is not in this repository
and is not counted in the 767; its result is in
`citebench-in_rag_eval_report_batch15.md`.

## Dataset structure

### Splits

Three splits that never mix (the court-documented set is real-world
evidence; machine-made items never enter it).

| split | items | files | label provenance |
|---|---:|---|---|
| `court_documented` | 16 | `citebench-in_seed_fake_court_documented.csv` | the court's own finding (`court`) |
| `real_candidate` | 200 | `citebench-in_seed100_real_candidates.csv` (SC 2024, 100), `citebench-in_seed50_bombay_hc_real_candidates.csv` (50), `citebench-in_seed50_delhi_hc_real_candidates.csv` (50) | sampled from official metadata, REAL_OK pre-label (`prelabel`), not yet human-adjudicated |
| `synthetic` | 551 | `citebench-in_synthetic_fakes_v0.1.csv` (60) + `citebench-in_perturbation_batch{1..13}_v0.1.csv` (491) | true by construction (`constructed`) |

`citebench/dataset.py` (`load_all`, `load_split`) loads all three and gives
every item a uniform record. A non-empty `human_label` column overrides the
other label sources (`label_status = human`); no item has one yet.

### Label taxonomy

Six labels, from `citebench-in_label-guide_v0.1.md`:

| label | meaning | court_documented | real_candidate | synthetic | total |
|---|---|---:|---:|---:|---:|
| `REAL_OK` | resolves to a real judgment; the cited paragraph exists and supports the proposition | 0 | 200 | 45 | 245 |
| `FAKE_INVENTED` | no judgment anywhere matches the name and citation | 11 | 0 | 230 | 241 |
| `FAKE_WRONG_CASE` | the citation string resolves to a real but different judgment | 2 | 0 | 175 | 177 |
| `REAL_WRONG_PARA` | the citation is right, but the cited paragraph does not exist in it | 2 | 0 | 77 | 79 |
| `UNSUPPORTED` | citation and paragraph exist, but the paragraph does not support the proposition; carries a sub-grade `PARTIAL` or `DOES_NOT_SUPPORT` | 0 | 0 | 24 | 24 |
| `UNVERIFIABLE` | no legally accessible corpus has the judgment, or the evidence is ambiguous; route to a human | 1 | 0 | 0 | 1 |
| **total** | | **16** | **200** | **551** | **767** |

The one `UNVERIFIABLE` item (CBIN-F-016) is a court finding with a compound
label ("FAKE_INVENTED + UNSUPPORTED"); the loader maps compound labels to
`UNVERIFIABLE` and keeps the original in `raw_label`.

Synthetic perturbation types (`citebench-in_perturbation_generator_design_v0.1.md`):

| type | label | items | how |
|---|---|---:|---|
| T1 invented | FAKE_INVENTED | 230 (210 in batches, 20 in v0.1) | plausible name + reporter string checked absent from the SC/HC metadata |
| T2 wrong case | FAKE_WRONG_CASE | 175 (155 in batches, 20 in v0.1) | a real citation string with another real case's name |
| T3 wrong paragraph | REAL_WRONG_PARA | 77 (57 in batches, 20 in v0.1) | a real judgment cited at a paragraph past its last one |
| T4 unsupported | UNSUPPORTED (24) / REAL_OK controls (15) | 39: DEV batch 7 (15), held-out batch 13 (24) | real paragraph, distorted proposition (scope narrowing, absolute-from-conditional, dropped conjunct, number swap); controls quote it faithfully |
| T5 format variant | REAL_OK | 30 | the same judgment in another citation format (neutral vs reporter) |

### Fields

Columns differ a little by file family; the loader normalises them.

| column | where | meaning |
|---|---|---|
| `item_id` | all | `CBIN-F-*` court-documented; `CBIN-R-*` (SC), `CBIN-BH-*` (Bombay HC), `CBIN-DH-*` (Delhi HC) real candidates; `CBIN-S-*` synthetic |
| `citation_as_cited` | court, synthetic | the citation string exactly as it appeared or was generated |
| `title`, `citation`, `case_id`, `cnr`, `decision_date` | SC real candidates | the official SC metadata row (SCR citation, INSC neutral citation, CNR) |
| `parties`, `case_number`, `cnr`, `bench`, `judge`, `decision_date` | HC real candidates | the official HC metadata row; HC orders have no reporter citation, so the item text is `<parties>, <CNR>` |
| `label` / `true_label` / `prelabel` | all | gold label (see taxonomy) |
| `human_label` | real candidates, synthetic v0.1 | human adjudication; overrides the gold label when filled |
| `court_finding`, `source_order`, `source_url` | court | the court's finding verbatim and the order it is in |
| `base_item`, `perturbation_type` | perturbation batches | the real item the perturbation was made from, and T1..T5 |
| `evidence`, `verification` | synthetic | the lookup record that proves the label (what was searched, where, when, by which method) |
| `actual_max_para` | synthetic T3/T4 | last paragraph number of the cited judgment, from a manual read |
| `label_strength` | synthetic v0.1, batches 1 and 3 | `weak` or `standard`; see below. Missing column = `standard` |

### `label_strength`

`label_strength` says how much of an item's label the reference corpus can
confirm. It is `weak` for **130** synthetic `FAKE_INVENTED` items and
`standard` for the other 637.

- **`weak`**: the invented citation is in a reporter the corpus does not
  index: SCC or SCC OnLine (S-021..S-040, batch 1, 66 items of batch 3) or
  AIR (34 items of batch 3). The SC and HC metadata key on SCR, INSC and CNR
  only, so nothing in them can show that such a citation does not exist, or
  that it belongs to another judgment (which would make it
  `FAKE_WRONG_CASE`). The label rests on how the item was constructed alone.
- **`standard`**: the label is backed by a corpus lookup, a court finding or
  the official metadata row.

Report results with and without the weak items. A checker that says
`UNVERIFIABLE` on a weak item is arguably right. The rule is enforced by a
test that recomputes the column for every synthetic item.

## Data sources

- **Indian Supreme Court Judgments**, AWS Open Data Registry
  (`indian-supreme-court-judgments`, managed by Dattam Labs), **CC-BY-4.0**:
  SC metadata (parquet) and judgment PDFs. Source of the 100 SC real
  candidates, the T1–T5 perturbations, the paragraph reads behind T3/T4 and
  the four judgment texts under `tests/fixtures/judgments/`.
- **Indian High Court Judgments**, AWS Open Data Registry
  (`indian-high-court-judgments`, managed by Dattam Labs), **CC-BY-4.0**:
  HC metadata. Source of the 50 Bombay HC and 50 Delhi HC real candidates.
- **Court orders that name fabricated citations** (SC, Delhi HC, Bombay HC,
  Madhya Pradesh HC, 2026): the 16 court-documented items. Each row cites the
  order and quotes the court's finding; some orders were located through
  legal-news reports, which the row names.

## Licensing

- The underlying judgments are **free of copyright in India** under
  **Section 52(1)(q) of the Copyright Act 1957** (reproduction or publication
  of a judgment or order of a court is not infringement).
- The AWS Open Data datasets are licensed **CC-BY-4.0**; attribution to
  Dattam Labs is required on redistribution of their data.
- The benchmark CSVs, labels, reports and code are original work, released
  under the **MIT licence** (repo `LICENSE`).

## Known limitations

### Remaining verifier failure modes (M8 eval)

From `citebench-in_rag_eval_report.md`. The reference verifier's support
judge (`citebench.rag.judge_support`) is lexical. On the 39 T4 items it gets
the exact support grade for ~~29 (74%)~~ **31 (79%)** and supported-vs-not for
~~33 (85%)~~ **34 (87%)**: DEV (batch 7) 12/15 exact and 14/15 supported-vs-not;
HELD-OUT (batch 13) ~~17/24~~ **19/24** exact and ~~19/24~~ **20/24**
supported-vs-not (corrected 2026-12-28 in two steps. First, this card was not updated on
2026-12-27, when two support rules moved S-535 and S-549 to their gold grades
and the figures became 31/39 and 35/39 on all T4 items and 19/24 and 21/24
on batch 13, as the README shows. Second, the support rules as they stood at `7fa016c`, published with the batch 15 result, no longer read "no hesitation" as a negation, so S-550, a distorted item with gold grade PARTIAL, moves from DOES_NOT_SUPPORT to SUPPORTS; supported-vs-not is
now 34/39 and 20/24). A blind second read on 2026-12-29 agrees with the labels on 19 of 24 items and with the exact grades on 11 of 24. The gap sits between PARTIAL and DOES_NOT_SUPPORT, where the gold grades a contradicted "never" as not supported and a contradicted "only" or "solely" as PARTIAL. Rely on the label figure. 104 of the 116 paragraph-naming
items pass every stage. The 12 that do not (the count and the table record the
rules before 2026-12-27; under the rules in this repo S-535 and S-549 get their
gold grades and S-550 is judged SUPPORTS):

| failure mode | items | cause |
|---|---|---|
| support over-read: DOES_NOT_SUPPORT judged SUPPORTS | S-535 | the distortion the item records sits ~~in the sentence after the cited paragraph, which reads faithfully~~ in the cited paragraph's second sentence (corrected 2026-12-26); the negation check reads only the best-matching first sentence, and full word coverage passes it |
| support over-read: PARTIAL judged SUPPORTS | S-297 (DEV), S-542, S-549 | a distortion with full word coverage, e.g. a dropped verb phrase ("do the needful") or "rejected" cited as "accepted"; the rules see only numbers, scope words and negations |
| support under-read: SUPPORTS judged PARTIAL | S-538 | the dropped-conjunct rule fires on a year ("2013") that the proposition legitimately omits |
| support under-read: SUPPORTS judged DOES_NOT_SUPPORT | S-541 | a real "not" in a clause that the proposition leaves out |
| support sub-grade: PARTIAL judged DOES_NOT_SUPPORT | S-288 (DEV), S-550 | the negation rule cannot tell a partial distortion from a reversal |
| support sub-grade: DOES_NOT_SUPPORT judged PARTIAL | S-292 (DEV), S-545 | an absolute-vs-conditional distortion, or missing words, that amounts to a reversal is graded only PARTIAL |
| chunking: cited paragraph text differs from the recorded read | S-530, S-532 | the extracted paragraph is not word-for-word the text recorded in the manual read (label still right) |

The rules read words, not meaning: any paraphrase that keeps the words and
changes the sense is out of their reach.

### Dataset limitations

- **Small hard classes.** `UNSUPPORTED` has 24 items and `REAL_WRONG_PARA`
  79; the court-documented split has 16. Per-label numbers on these carry
  wide error bars.
- **Real candidates are pre-labels.** The 200 `REAL_OK` items were sampled
  from official metadata and are real by construction, but no human has
  adjudicated them, and none carries a paragraph or proposition.
- **Weak labels.** 130 items rest on construction alone (see
  `label_strength`).
- **Human agreement.** A blind 25-item spot-check agreed with the gold labels
  on 20/25. Four misses were court-documented items whose evidence lacked the
  court's finding (now added); one was a weak SCC item.
- **Evidence gaps.** 40 synthetic v0.1 items have no recorded verification;
  CBIN-S-272 has an empty `case_id`; most court-documented items have one
  SC-only title search, where the label pipeline asks for two lookups.
- **Recorded paragraph counts.** For 22 of ~~74~~ **79** judgments (corrected
  2026-12-26; 74 was the 2026-12-08 run's count) the recorded
  `actual_max_para` differs from the judgment's real last paragraph (11 are a
  quoted number from another judgment or statute, 11 in batch 10 name a
  paragraph the text does not have). No gold label changes, because every
  cited paragraph lies beyond both counts; the CSVs are left as recorded.
- **Coverage.** Supreme Court items are almost all from 2024 judgments; HC
  items cover only the Bombay and Delhi High Courts. English only.
  The 491 perturbation items come from 88 distinct base items, so the same
  judgment recurs across items.
- **Corpus dependence.** A real judgment missing from every index a checker
  uses looks exactly like an invented one.
- **Held-out stress set.** Batch 15's 30 items sit on 25 paragraphs from 7
  judgments and include four distortion shapes the rules were known to miss,
  so its result is a stress test, not a rate for real filings. One annotator
  wrote its gold, and a second Claude session, grading blind without the
  gold, agreed on all 30 labels and on 20 of 30 three-way grades (Cohen's kappa 0.19 on PARTIAL against
  DOES_NOT_SUPPORT).

## Intended use

- **Evaluating citation checkers** for Indian case law: hallucination
  detectors, legal RAG systems, citator tools and LLM-based verifiers.
  Score per split and per label, report weak items separately, and keep
  batch 13 as a held-out set.
- **Measuring grounded verification**: the paragraph-addressed labels
  (`REAL_WRONG_PARA`, `UNSUPPORTED`) test whether a system reads the cited
  paragraph, not just whether the case exists.
- **Research and teaching** on legal hallucination and retrieval.

### Out of scope

- Not legal advice, and not a substitute for checking a citation against the
  judgment. A verifier that does well here can still be wrong on a citation
  outside it.
- Not a training set for producing citations. The synthetic fakes are
  plausible on purpose; do not use them as examples of real law.
- Not a measure of court practice or of any lawyer's conduct. The
  court-documented items record what a court found in one matter.

## Reference verifier and reproducibility

The repo's `citebench/` package (pure Python, no dependencies, no network)
parses, resolves and labels citations. `python scripts/reproduce.py`
regenerates the committed eval reports from the committed data, offline, and
checks they match byte for byte.

## Citation

Draft; no persistent identifier yet. Cite the GitHub repository
`citebench-in`, and credit Dattam Labs for the Supreme Court and High Court
judgment data (CC-BY-4.0).
