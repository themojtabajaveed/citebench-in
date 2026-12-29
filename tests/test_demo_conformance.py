"""The demo (demo/) and its JavaScript port of judge_support.

- the committed conformance file is what the Python judge produces now;
- the JavaScript port reproduces it (tests/js/entailment_conformance.js, run
  with node; skipped when node is not installed, unless
  CITEBENCH_REQUIRE_NODE is set, as it is in CI);
- the bundled examples are synthetic and get the verdict they claim;
- the demo has no network calls in it.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from citebench.rag import judge_support
from scripts.gen_entailment_conformance import (
    OUT, VERDICT_OF_RULE, build, demo_examples, render, rule_of,
)

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
JS_TEST = ROOT / "tests" / "js" / "entailment_conformance.js"


def test_conformance_file_is_current():
    assert OUT.read_text(encoding="utf-8") == render(build()), (
        "tests/fixtures/entailment_conformance.json is stale: "
        "run `python -m scripts.gen_entailment_conformance` and update demo/entailment.js to match")


def test_conformance_cases_cover_every_rule():
    rules = {c["expected"]["rule"] for c in build()["cases"]}
    assert rules == set(VERDICT_OF_RULE)


def test_js_port_matches_python():
    node = shutil.which("node")
    if node is None:
        if os.environ.get("CITEBENCH_REQUIRE_NODE"):
            pytest.fail("CITEBENCH_REQUIRE_NODE is set but node is not on PATH")
        pytest.skip("node not installed")
    r = subprocess.run([node, str(JS_TEST)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("OK:")


def test_examples_are_synthetic_and_get_their_verdict():
    examples = demo_examples()
    assert 3 <= len(examples) <= 5
    assert {ex["expected"] for ex in examples} == set(VERDICT_OF_RULE.values())
    for ex in examples:
        assert ex["id"].startswith("synthetic-")
        j = judge_support(ex["claim"], ex["passage"])
        assert VERDICT_OF_RULE[rule_of(j)] == ex["expected"], (ex["id"], j.reason)
    assert "SYNTHETIC" in (DEMO / "examples.js").read_text(encoding="utf-8")


def test_demo_makes_no_network_calls():
    banned = re.compile(r"https?://|//[a-z0-9.-]+\.[a-z]{2,}/|\bfetch\s*\(|XMLHttpRequest|WebSocket|"
                        r"EventSource|sendBeacon|\bimport\s*\(|<link\b|@import", re.I)
    files = sorted(DEMO.glob("*"))
    assert {f.name for f in files} == {"index.html", "entailment.js", "examples.js", "app.js"}
    for f in files:
        hits = banned.findall(f.read_text(encoding="utf-8"))
        assert not hits, (f.name, hits)
    html = (DEMO / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'<script src="([^"]+)"', html) == ["examples.js", "entailment.js", "app.js"]
    assert "connect-src 'none'" in html


def test_stated_counts_match_the_code():
    # The demo's rule list (demo/app.js RULES) names every rule of the judge, and
    # the intro's static count matches it ("Otherwise" is the fallback, not a rule).
    app = (DEMO / "app.js").read_text(encoding="utf-8")
    listed = re.findall(r'^\s*\["([a-z_]+)", "', app.split("var RULES = [", 1)[1].split("];", 1)[0], re.M)
    assert set(listed) == set(VERDICT_OF_RULE) and listed[-1] == "supports"
    words = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"]
    html = (DEMO / "index.html").read_text(encoding="utf-8")
    assert f'<span id="rule-count">{words[len(listed) - 1]}</span> fixed lexical rules' in html
    # The README's conformance paragraph states the case counts of the committed file.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    cases = build()["cases"]
    assert f"runs the Python judge over {len(cases)} cases" in readme
    recorded = sum("/recorded-para-" in c["id"] for c in cases)
    assert f"every T4 item with a recorded paragraph quote ({recorded})" in readme
