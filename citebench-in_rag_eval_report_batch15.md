# CiteBench-IN RAG eval: batch 15 held-out result

Batch 15 is a held-out stress set of 30 T4 items, on 25 paragraphs from 7
Supreme Court of India judgments of 2024 that the benchmark had not used
before: 24 propositions that distort the cited paragraph and 6 faithful
controls. It was scored once, on 2026-12-28, with
`python -m scripts.run_rag_eval --offline`, the SC 2024 metadata index (782
records) and a local cache of the judgment PDFs.

The rules were scored at commit `7fa016c`. The rule files published in
this commit (`citebench/rag.py` and its JavaScript port `demo/entailment.js`,
with the demo's rule labels, the conformance generator and file, and the rule
tests) are those files as they stood at `7fa016c`. The run was made from a
commit two steps after `7fa016c` that added only the batch 15 files and their
tests; the rule code in it is byte-identical to `7fa016c`. This number is the
state at that commit and says nothing about any later rule change.

The 30 items are held out. They are not in this repository, and they are
available to a researcher on request.

## Result

The checker caught 13 of the 24 distorted citations and passed 5 of the 6
faithful controls.

24 of the 30 items are distorted, so a checker that answered "unsupported"
every time would get 24 of 30 labels right (80%). This checker got 18 of 30
(60%), below that line. A label figure on this set is not a measure of skill
unless it is read against that 80%.

Balanced accuracy, the mean of the two rates above, is 69%. Its chance level
is 50% whatever the mix of items, so it is the measure that shows the checker
does better than chance once the two classes are weighted equally.

| measure (30 items on 25 paragraphs from 7 judgments) | batch 15 |
|---|---:|
| distorted citations caught (label UNSUPPORTED) | 13/24 (54%; 35 to 72%) |
| faithful controls passed (graded SUPPORTS) | 5/6 (83%; 44 to 97%) |
| balanced accuracy (chance level 50%) | 69% |
| pipeline label = gold label | 18/30 (60%; 42 to 75%), against 24/30 (80%) for always answering "unsupported" |
| items called supported that are faithful | 5/16 (31%) |
| exact support grade, not settled (see "How far the gold holds") | 12/30 (40%; 25 to 58%), against 14/30 (47%) for always answering the commonest grade |

The ranges are 95% Wilson intervals. They treat the 30 items as independent,
and they are not: items from one judgment share its text extraction and its
drafting, and five paragraphs carry two items each. The true uncertainty is
wider than the ranges show. Six controls are too few to say much about false
alarms.

## Distorted citations caught, by type

| type | caught |
|---|---:|
| clause dropped | 3/4 |
| number swapped | 2/4 |
| negation flipped | 2/4 |
| condition or exception dropped | 2/4 |
| scope widened | 2/4 |
| scope narrowed | 2/4 |
| faithful controls passed | 5/6 |

## Labels right, by judgment

The judgments are not named, so that the set stays held out.

| judgment | items | label right |
|---|---:|---:|
| 1 | 5 | 5 |
| 2 | 4 | 4 |
| 3 | 4 | 3 |
| 4 | 5 | 3 |
| 5 | 4 | 1 |
| 6 | 4 | 1 |
| 7 | 4 | 1 |

Two judgments account for 9 of the 18 right labels.

## How far the gold holds

One annotator, a Claude session that had read a private write-up of the
rules' known failure shapes, wrote the items and their gold grades. The
project's author read the grades as the first review. A second Claude session
then graded all 30 items blind, without seeing the gold. It agreed with the
gold on all 30 labels (supported or not) and on 20 of the 30 three-way grades.
All ten disagreements were PARTIAL against DOES_NOT_SUPPORT; on the 24
distorted items, Cohen's kappa for that split is 0.19.

So the three-way grade figure is not settled: a second reader graded a third
of the items differently, and the two reads are not yet reconciled. The label
figures, on which both readers agree item for item, are what holds.

## What the set does and does not show

Batch 15 is a stress test, not a sample of real filing errors. Four shapes of
distortion that the rules were already known to miss were built into it on
purpose:

- the flip of the half of a sentence that carries no negation;
- a negation that follows, in another sentence, the subject it denies;
- two numbers swapped where the same words sit next to both;
- a dropped clause that leaves every word of the proposition in the paragraph.

The rules missed all four. Of the five items built on them, four passed as
supported (S-582, S-586, S-596, S-600). The fifth (S-598) was flagged only
because its rewording lowered word coverage, not because the flip was seen.

At least two of the 13 catches were right for the wrong reason: S-593 was
flagged for "without", read as a negation, and S-611 for "including but not
limited to", read the same way.

None of these figures is a rate for real filings.

## Against batch 14

The batch 14 result in `citebench-in_rag_eval_report_batch14.md` was scored
on other rules (`3b17fd9`) and other items, so the two reports cannot be
compared row for row.
