# CiteBench-IN - Week 1 plan (7 Dec 2026, planning only, nothing public)

Independent, public, labelled benchmark of real / fabricated / wrong Indian
case citations, plus an open verifier and MCP server. Context anchor:
Pooja Ramesh Singh v. J&K Bank (SC, 2 Jul 2026, 2026 INSC 668) - citing
unverified judgments is advocate misconduct; BCI told to frame norms.

## 1. Gap check (done today, verified live)

Indian citation checkers with a public interface found today:
- CounselGrid CiteCheck - https://citations.counselgrid.com/ (paste/upload
  draft, flags invented citations, stale IPC/CrPC -> BNS mapping)
- LawLens - https://lawlens.in/ (DOCX in/out; claims SC + 25 High Courts +
  6 tribunals corpus, paragraph-pinned flags, scores)
- Jagriq Verified - https://jagriq.com/product/verified (resolves citations,
  good-law indicator, statute currency)
- Manupatra Citation Verifier - browser extension, launched May 2026
  (https://www.barandbench.com/law-firms/view-point/when-ai-invents-the-law-why-citation-verification-matters)

Honest correction to the Claude report: "no one covers High Courts" is too
strong - LawLens advertises 25-HC coverage and paragraph-pinned flags, and
Jagriq links to the paragraph. What is still genuinely missing, and remains
CiteBench-IN's gap:
a. no public labelled dataset of real/fake/wrong Indian citations;
b. no independent head-to-head accuracy numbers (all figures self-reported);
c. no check of whether the cited paragraph supports the claim (entailment).
No Indian citation-verification benchmark found on GitHub or Hugging Face
today. IL-PCR (Exploration-Lab) is prior-case retrieval, not verification,
and is CC-BY-NC research-only: adjacent, not a substitute.

## 2. Data (done today, download proven)

- Supreme Court: Dattam Labs AWS Open Data, CC-BY-4.0, 1950-2026, updated
  bi-monthly, ~35K English judgments. Bulk tar + per-year metadata parquet,
  no AWS account needed.
  Registry: https://registry.opendata.aws/indian-supreme-court-judgments/
  Proof: downloaded metadata/parquet/year=2024 (895 KB, 782 judgments, all
  with SCR citations, decision dates, INSC case IDs, CNRs) and parsed it.
- High Courts (25): same publisher, CC-BY-4.0, quarterly updates, partitioned
  by year/court/bench. Registry:
  https://registry.opendata.aws/indian-high-court-judgments/
  Bucket listing confirmed live today.
- Recent judgments (last 2-3 months, not yet in buckets): official eCourts
  portal judgments.ecourts.gov.in via the open-source bharat-courts SDK
  (handles its CAPTCHA with OCR; respectful-rate scraping).
  https://github.com/iamshouvikmitra/bharat-courts
- Licence: CC-BY-4.0 permits reuse and redistribution with attribution.
  Zero spend, all free.

## 3. Done today (in my sandbox, private)

- Seed set of court-documented fake citations: 14 entries from 4 court
  orders (SC Jul 2026: 6; Delhi HC Jul 2026: 6; MP HC Nov 2026: 1; Bombay
  HC Nov 2026: 1 pending name extraction) - file
  citebench-in_seed_fake_court_documented.csv.
- Label guide v0.1 with court-derived categories (FAKE_INVENTED,
  FAKE_WRONG_CASE, REAL_WRONG_PARA, UNSUPPORTED, UNVERIFIABLE) - file
  citebench-in_label-guide_v0.1.md.
- 100 real-citation candidates sampled from SC 2024 metadata with
  prelabels - file citebench-in_seed100_real_candidates.csv.

## 4. Rest of Week 1

Mine (no spend, nothing public, no sign-in needed):
- Generate 50-100 synthetic fakes by mutating real citations (party swap,
  wrong year/volume/page, reversed parties, plausible-but-wrong SCC OnLine
  strings). Kept in a separate synthetic split.
- Confirm Delhi HC partition and citation field in the HC metadata; pull a
  Delhi HC year sample so the benchmark covers one High Court.
- Download a handful of judgment PDFs and test paragraph extraction
  (needed later for the REAL_WRONG_PARA and UNSUPPORTED labels).
- Verify each court-documented fake against the open corpus and record the
  failed-lookup evidence (the label guide requires it).
- Package everything as a zip / repo-ready folder.

His (only what I cannot do):
- Create the private GitHub repo `citebench-in` on his account (2 min), or
  tell me to keep working repoless and hand him a zip.
- Spot-check ~25 of my pre-labelled items (about 1-2 hours, sheet provided)
  to calibrate the label guide - this is the human-adjudication pass his
  other projects use.

## 5. Risks and unknowns

- HC metadata may not carry SCC-style citations the way SC metadata carries
  SCR ones; HC items may need case-number-based identifiers. Unverified.
- Lawyers cite SCC / SCC OnLine; the free corpus indexes SCR/INSC/CNR. The
  mapping between them is real work, not a detail. It is also part of the
  benchmark's difficulty, so it belongs in scope, not out.
- Paragraph-level checks need judgment PDFs, not metadata. Full SC corpus
  is ~52 GB; per-year English tars are a few GB. Storage on his MacBook Air
  is a constraint; selective per-year download recommended.
- Buckets lag 2-3 months; fresh-judgment checks need the eCourts portal
  path, which is CAPTCHA-gated. Fine for benchmark construction, relevant
  later for a live verifier.
- Self-reported accuracy claims by the four checkers are unverified; any
  head-to-head we publish later must be reproducible to stay honest.

## 6. Decisions needed from him (numbered, no rush)

1. Private repo `citebench-in` on his GitHub - he creates it, or I work
   repoless and hand over a zip?
2. English-only for v0.1? (recommend yes; regional-language texts later)
3. Delhi HC as the High Court slice? (recommend yes - two documented fake-
   citation orders are from Delhi-adjacent litigation, good story fit)
4. Spot-check slot this week: 25 items, ~1-2 hours. Yes/no.
5. Deferred (not this week): dataset licence when public (CC-BY-4.0 matches
   the sources; CC-BY-NC blocks commercial reuse by the tools we benchmark);
   Gemini free-tier key for later entailment experiments.
