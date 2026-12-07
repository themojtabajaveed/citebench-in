# CiteBench-IN label guide v0.1 (draft, 7 Dec 2026)

Scope: one item = one citation as it appears in a legal draft or judgment,
with the paragraph or proposition it is offered for (when present).

## Labels

1. REAL_OK
   The citation resolves to a real judgment, and the quoted paragraph or
   proposition exists in that judgment.

2. FAKE_INVENTED
   No judgment anywhere matches the case name and citation.
   Court-documented example: ICICI Bank Ltd. v. Urban Infrastructure Real
   Estate Ltd., (2019) 16 SCC 528 (Supreme Court, Pooja Ramesh Singh v.
   J&K Bank, 2026 INSC 668, para 15: "Non existent citation").

3. FAKE_WRONG_CASE
   The citation string resolves to a real but DIFFERENT judgment.
   Court-documented example: "State Bank of India v. M/s Shree Ram Urban
   Infrastructure Ltd., 2020 SCC OnLine SC 341" - that reporter cite is
   actually M. Subramaniam v. S. Janaki, (2020) 16 SCC 728 (same judgment,
   para 15 footnote 6).

4. REAL_WRONG_PARA
   The citation is correct, but the quoted paragraph or holding does not
   exist in that judgment.
   Court-documented example: Everest Kento Cylinders Ltd. v. Union of
   India, (2015) 2 SCC 1 (same judgment, para 15: "Correct citation but
   non existent paragraph").

5. UNSUPPORTED
   Citation and paragraph both exist, but the paragraph does not support
   the proposition it is cited for. Sub-labels: SUPPORTS / PARTIAL /
   DOES_NOT_SUPPORT. Requires the claim text; judged on the paragraph, not
   the whole judgment.

6. UNVERIFIABLE
   The judgment is not available in any corpus we can legally access, or
   evidence is ambiguous. Route to human review. Never guess a label to
   avoid this one.

## Rules

- Every label carries evidence: the source PDF page/paragraph, or the
  failed-lookup record (what was searched, where, when).
- Machine pre-labels, human adjudicates. Conflicts go to UNVERIFIABLE
  until a human resolves them.
- Citation format variants (SCC, SCC OnLine, SCR, INSC, CNR) of the same
  judgment are the same item, not new items; format robustness is a
  separate benchmark axis.
- No invented items enter the court-documented seed set; only citations a
  court order names as fake or wrong.
- Machine-generated fakes (mutations of real citations) live in a separate
  split, marked synthetic, never mixed into the court-documented set.
