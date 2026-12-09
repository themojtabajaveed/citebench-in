#!/usr/bin/env node
/*
 * Conformance: demo/entailment.js must reproduce citebench.rag.judge_support.
 *
 *   node tests/js/entailment_conformance.js
 *
 * Reads tests/fixtures/entailment_conformance.json (written from the Python
 * judge by `python -m scripts.gen_entailment_conformance`), runs the
 * JavaScript port on every case and compares every field. Also checks that the
 * port's whitespace set is exactly Python's, over all code points. Exits 1 on
 * any difference. Node standard library only.
 */
"use strict";
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..", "..");
const E = require(path.join(root, "demo", "entailment.js"));
const data = JSON.parse(fs.readFileSync(
  path.join(root, "tests", "fixtures", "entailment_conformance.json"), "utf8"));

const FIELDS = ["support", "coverage", "missing", "sentence", "reason", "rule", "verdict"];
const failures = [];

const pyWs = new Set(data.python_whitespace);
for (let cp = 0; cp < 0x110000; cp++) {
  if (cp >= 0xd800 && cp <= 0xdfff) continue;   // lone surrogates: not text
  if (E.isPyWhitespace(String.fromCodePoint(cp)) !== pyWs.has(cp)) {
    failures.push(`whitespace U+${cp.toString(16).padStart(4, "0")}: ` +
                  `js=${E.isPyWhitespace(String.fromCodePoint(cp))} python=${pyWs.has(cp)}`);
  }
}

const counts = {};
for (const c of data.cases) {
  const got = E.judgeSupport(c.proposition, c.paragraph);
  for (const f of FIELDS) {
    const a = JSON.stringify(got[f]), b = JSON.stringify(c.expected[f]);
    if (a !== b) failures.push(`${c.id} ${f}:\n    js:     ${a}\n    python: ${b}`);
  }
  counts[c.expected.verdict] = (counts[c.expected.verdict] || 0) + 1;
}

if (failures.length) {
  console.error(`FAIL: ${failures.length} difference(s) between demo/entailment.js and judge_support`);
  for (const f of failures.slice(0, 50)) console.error("  " + f);
  process.exit(1);
}
console.log(`OK: ${data.cases.length} cases, JS == Python on every field ` +
            `(${Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(", ")}); whitespace set identical`);
