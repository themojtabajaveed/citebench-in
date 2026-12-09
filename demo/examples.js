/*
 * SYNTHETIC examples for the demo. Every claim and passage below is invented
 * for illustration: none is taken from, or describes, any real judgment, and
 * the parties and courts are unnamed on purpose. One example per verdict.
 *
 * The block between the markers is plain JSON:
 * scripts/gen_entailment_conformance.py reads it, runs the Python judge on each
 * example, and tests/test_demo_conformance.py checks each `expected` verdict.
 */
var CITEBENCH_EXAMPLES = /* BEGIN EXAMPLES */[
 {
  "id": "synthetic-1-entailed",
  "title": "Notice without hearing",
  "expected": "entailed",
  "claim": "the tribunal held that a reassessment notice issued without hearing the assessee is invalid",
  "passage": "The Tribunal heard learned counsel for both sides at length. It held that a reassessment notice issued without first hearing the assessee is invalid and must be quashed."
 },
 {
  "id": "synthetic-2-scope-restricted",
  "title": "“The only ground” for cancelling bail",
  "expected": "scope_restricted",
  "claim": "the only ground for cancelling bail is misuse of liberty by the accused",
  "passage": "Misuse of liberty by the accused is a recognised ground for cancelling bail already granted. Each case turns on its own facts."
 },
 {
  "id": "synthetic-3-absolute-vs-conditional",
  "title": "“Never” vs “however … if”",
  "expected": "absolute_vs_conditional",
  "claim": "a second appeal will never lie against a concurrent finding of fact",
  "passage": "As a rule, a second appeal does not lie against a concurrent finding of fact; however, it will lie if the finding is perverse or rests on no evidence at all."
 },
 {
  "id": "synthetic-4-dropped-conjunct",
  "title": "Sections 304 and 302, cited as 302",
  "expected": "dropped_conjunct",
  "claim": "the trial court convicted the accused under Section 302 of the Indian Penal Code",
  "passage": "The trial court convicted the accused under Sections 304 and 302 of the Indian Penal Code and sentenced them to rigorous imprisonment."
 },
 {
  "id": "synthetic-5-neutral",
  "title": "Compensation the passage never mentions",
  "expected": "neutral",
  "claim": "the High Court directed the State to pay compensation of Rs. 5 lakh to the family of the deceased",
  "passage": "The High Court directed the State to complete a fresh inquiry within three months. No order as to costs."
 }
]/* END EXAMPLES */;

if (typeof module !== "undefined" && module.exports) module.exports = CITEBENCH_EXAMPLES;
