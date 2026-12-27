# CiteBench-IN RAG eval: batch 14 held-out result

Batch 14 is a held-out set of 30 T4 items from 7 Supreme Court of India
judgments of 2024 that the benchmark had not used before: 24 propositions
that distort the cited paragraph and 6 faithful controls. It was scored once,
on 2026-12-27, with `python -m scripts.run_rag_eval --offline`, the SC 2024
metadata index (782 records) and a local cache of the judgment PDFs.

The rules were scored at commit `3b17fd9`. The rule files published in this
commit (`citebench/rag.py` and its JavaScript port `demo/entailment.js`) are
those files as they stood at `3b17fd9`. This number is the state at that
commit and says nothing about any later rule change.

The 30 items are held out. They are not in this repository, and they are
available to a researcher on request.

## Result

| measure | batch 14 |
|---|---:|
| exact support grade | 18/30 (60%) |
| pipeline label = gold label | 22/30 (73%) |
| faithful controls graded SUPPORTS | 3/6 |

## By distortion type

Exact support grade, per type of distortion:

| type | exact |
|---|---:|
| negation flipped | 4/4 |
| clause dropped | 3/4 |
| scope widened | 3/4 |
| scope narrowed | 3/4 |
| number swapped | 1/4 |
| condition or exception dropped | 1/4 |
| faithful controls | 3/6 |

## What went wrong

- **Rule B never fired**, on any of the 30 items, including all four number
  swaps. It reads only numbers written as digits, and it needs a clause break
  to split a sentence on. In one of the four swaps the swapped number is
  written in words, so the rule does not see it. In the other three the
  numbers are digits, but no sentence that holds them splits into clauses
  with a number of their own, so the rule had nothing to compare.
- **Rule A fired twice.** On CBIN-S-569 it was right. On CBIN-S-578 it was
  wrong: it read "not only ... but" as a negation.
- **Three of the six faithful controls were wrongly flagged as distorted.**
- **Five of the seven correct PARTIAL grades were right by coverage, not by a
  rule.** Their word coverage landed between 50% and 80%, which gives PARTIAL
  whatever the paragraph says. No rule recognised the distortion in them.

## Against batch 13

On the same rules, batch 13, the older held-out set, scores 19 of 24 exact.
