# CiteBench-IN: Perturbation Generator Design (v0.1)

Purpose: turn verified REAL citations into controlled FAKE and WRONG variants for the synthetic split, so every synthetic item has a known ground-truth label by construction.

## Inputs

- `citebench-in_seed100_real_candidates.csv` (SC 2024 metadata)
- `citebench-in_seed50_bombay_hc_real_candidates.csv` (Bombay HC 2024 orders)
- Judgment PDFs fetched on demand for paragraph-aware variants

## Perturbation types (one label each)

| Type | Label produced | Method |
|---|---|---|
| T1 Invented citation | FAKE_INVENTED | Splice a real reporter string with a plausible but non-existent case name + volume/page, or a real case name with an impossible year/volume. Check candidate does not exist in the SC/HC metadata before accepting it. |
| T2 Wrong-case citation | FAKE_WRONG_CASE | Keep the citation string valid but swap the case name to a different real case. Both name and citation are real; together they are wrong. |
| T3 Real case, wrong paragraph | REAL_WRONG_PARA | Cite a real judgment for a proposition it does not contain at the cited paragraph. Built only from verified PDFs (see `verification` columns in `citebench-in_synthetic_fakes_v0.1.csv`). |
| T4 Unsupported proposition | UNSUPPORTED | Real citation, real paragraph, but the proposition stated is not what the paragraph holds. |
| T5 Format variants | (same label as base) | Neutral citation vs SCC vs AIR vs SCR forms of the same case; used to test resolution robustness, not to change labels. |

## Rules

- Never perturb a court-documented fake (CBIN-F-*). That split stays untouched evidence.
- Every generated item stores: base real item id, perturbation type, the exact string produced, and the check that proves its label.
- T1 candidates are rejected if they match any real metadata record (name + reporter cross-check).
- Anything that cannot be proved either way after lookup goes to UNVERIFIABLE, never into a labelled bucket. ("Never silently wrong.")

## Output schema

Same columns as `citebench-in_synthetic_fakes_v0.1.csv`: `item_id, citation_as_cited, label, base_item, perturbation_type, evidence, verification, actual_max_para`.

## Batch 13 (held-out T4 set)

24 T4 items (S-528..S-551) from 5 SC 2024 cases not used by batch 7, mixing 10 REAL_OK controls and 14 UNSUPPORTED items. Built for honest evaluation of entailment rules: rules were developed on the 15 batch-7 items (DEV), and batch 13 was scored only after the rules were frozen. Distortion types include scope narrowing ("only"/"solely"), absolute from conditional ("never"), dropped conjuncts, and number swaps. Labels assigned by manual paragraph read from the official S3 PDF.
