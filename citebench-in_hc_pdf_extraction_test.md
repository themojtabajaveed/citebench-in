# HC PDF extraction test (2026-12-07)

Question: do High Court judgment PDFs from the Dattam Labs S3 dataset extract clean numbered paragraphs like the SC PDFs?

Method: downloaded one 2024 judgment PDF per bench from `s3://indian-high-court-judgments` (`data/pdf/year=2024/court=<court>/bench=<bench>/<CNR>_1_<date>.pdf`), ran pdftotext, inspected paragraph numbering.

| Bench | PDF size | Text lines | Numbered paras | Notes |
|---|---|---|---|---|
| Bombay Aurangabad (hcaurdb) | 23 KB | 69 | yes (1-5) | Neutral citation 2024:BHC-AUG:15251-DB on line 1; "PER COURT :1." style |
| Bombay Goa (hcbgoa) | 34 KB | 57 | yes (1-3) | |
| Bombay Kolhapur (kolhcdb) | 35 KB | 89 | yes (1-5) | |
| Bombay Appellate Side (newas) | 29 KB | 496 | yes | case-number strings ("35062018") pollute naive max-para regex |
| Bombay Original Side (newos) | 29 KB | 626 | yes | years ("2024") pollute naive max-para regex |
| Delhi (court=7_26, dhcdb) | 44 KB | 88 | yes (to 29) | |

Result: extraction works on all tested benches. Paragraph-number parsing needs a stricter rule than line-initial digits: accept `N.` or `N)` at line start only when N is sequential or within a plausible range (1..~500), and cross-check against the neutral-citation line. That rule goes into the label pipeline's stage 4.

Delhi HC slice confirmed by the user (7 Dec 2026): `citebench-in_seed50_delhi_hc_real_candidates.csv` is the planned slice sample. The Bombay seed was built first by mistake (conflated with F-014 Quanta Logistics research) and is kept as a bonus second-court sample.
