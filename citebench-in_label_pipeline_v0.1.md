# CiteBench-IN: Label Pipeline (v0.1)

Purpose: the repeatable procedure for assigning one label to any citation string, with evidence. This is what the benchmark's checkers are later scored against.

## Label set (unchanged)

REAL_OK, FAKE_INVENTED, FAKE_WRONG_CASE, REAL_WRONG_PARA, UNSUPPORTED, UNVERIFIABLE

## Pipeline stages

1. **Parse.** Extract from the citation string: case name, reporter, year, volume, page / neutral citation, court. Accept SCC, SCC OnLine, AIR, SCR, INSC neutral forms.
2. **Resolve.** Match the parsed citation against:
   - SC metadata corpus 1950-2026 (43,596 judgments, Dattam Labs AWS Open Data, CC-BY-4.0)
   - HC metadata (partitioned year/court/bench; Bombay 2024 = court=27_1, five benches; Delhi = court=7_26)
   - Live sources only when metadata misses (indiankanoon, court sites)
   Outcome: matched record, or no match.
3. **Label on resolution.**
   - No match anywhere -> FAKE_INVENTED (after two independent lookups fail)
   - Match, but the case name differs -> FAKE_WRONG_CASE
   - Match and name agrees -> go to 4
4. **Paragraph check (when a proposition/paragraph is given).**
   - Fetch the judgment PDF; confirm the cited paragraph exists (`actual_max_para` guard) and states the proposition.
   - Paragraph beyond range or missing -> REAL_WRONG_PARA
   - Paragraph exists but does not support the proposition -> UNSUPPORTED
   - Supports it -> REAL_OK
5. **Evidence logging.** Every label is written with `method` + `evidence` + `check_date` into the evidence CSV. Ambiguity at any stage -> UNVERIFIABLE with the reason recorded.

## Quality gates

- 25-item human spot-check (pending Mujtaba's slot) before v0.1 freezes.
- Two-person or two-pass agreement on the court-documented split.
- Attribution to Dattam Labs on any redistributed data (CC-BY-4.0).
