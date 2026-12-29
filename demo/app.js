/*
 * Demo page logic: wires the inputs to CitebenchEntailment.judgeSupport
 * (demo/entailment.js) and renders the verdict. All rendering goes through
 * textContent: pasted text is never parsed as HTML. No network.
 */
(function () {
  "use strict";
  var E = window.CitebenchEntailment;
  var EXAMPLES = window.CITEBENCH_EXAMPLES || [];

  var RULES = [
    ["low_coverage", "Coverage under 50%", "DOES_NOT_SUPPORT"],
    ["negation_mismatch", "Negation on one side only", "DOES_NOT_SUPPORT"],
    ["negation_other_sentence", "Negation in another sentence", "DOES_NOT_SUPPORT"],
    ["scope_restricted", "Scope restrictor the passage lacks", "PARTIAL"],
    ["absolute_vs_conditional", "Absolute claim, conditional passage", "PARTIAL"],
    ["number_predicate", "Number tied to the wrong words", "PARTIAL"],
    ["dropped_conjunct", "Conjoined number dropped", "PARTIAL"],
    ["partial_coverage", "Coverage under 80% or a number missing", "PARTIAL"],
    ["supports", "Otherwise", "SUPPORTS"]
  ];

  // The intro's rule count is read from RULES; "Otherwise" is the fallback, not a rule.
  var NUMBER_WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
                      "Ten", "Eleven", "Twelve"];
  var ruleCount = RULES.filter(function (r) { return r[0] !== "supports"; }).length;
  document.getElementById("rule-count").textContent = NUMBER_WORDS[ruleCount] || String(ruleCount);

  var VERDICT_LABEL = {
    entailed: "Entailed",
    scope_restricted: "Scope restricted",
    absolute_vs_conditional: "Absolute vs conditional",
    dropped_conjunct: "Dropped conjunct",
    neutral: "Neutral"
  };

  var EXPLAIN = {
    supports: "The passage states the claim. At least 80% of the claim's content words appear in it, " +
      "negation agrees, no qualifier or number in the claim is missing from the passage.",
    scope_restricted: "The claim narrows the passage with a restricting word the passage never uses. " +
      "The passage may name one condition; the claim turns it into the only one.",
    absolute_vs_conditional: "The claim is absolute, but the passage's best-matching sentence carries a " +
      "condition or exception. A rule with exceptions has been cited as a rule without them.",
    dropped_conjunct: "The passage joins two items with “and”; the claim keeps one and silently drops " +
      "the other. Half of a conjunction is not the holding.",
    low_coverage: "The passage is about something else: fewer than half of the claim's content words appear in it.",
    negation_mismatch: "Only one side is negated in the best-matching sentence. The passage may say the " +
      "opposite of the claim, so the rules refuse to call it support.",
    partial_coverage: "The passage covers part of the claim only: some content words, or a number, " +
      "are not in it.",
    negation_other_sentence: "The claim is not negated, but in another sentence of the passage a " +
      "negation reaches a claim word that the best-matching sentence lacks. Part of what the claim " +
      "states may be what the passage denies.",
    number_predicate: "A word next to the claim's number sits, in the passage, next to a different " +
      "number of the same kind (weeks, hectares, rupees, a date), and never next to the claim's own. " +
      "Written numbers count (\u201cten weeks\u201d), and the passage's sentences are all searched, " +
      "so the claim may have tied the number to the wrong event."
  };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }

  var claim = $("claim"), passage = $("passage");

  // --- examples --------------------------------------------------------------------
  var chips = $("examples");
  EXAMPLES.forEach(function (ex, i) {
    var b = el("button", "chip");
    b.type = "button";
    b.appendChild(el("span", "chip-tag", "Synthetic " + (i + 1)));
    b.appendChild(el("span", "chip-title", ex.title));
    b.addEventListener("click", function () {
      claim.value = ex.claim;
      passage.value = ex.passage;
      Array.prototype.forEach.call(chips.children, function (c) { c.classList.remove("on"); });
      b.classList.add("on");
      run();
    });
    chips.appendChild(b);
  });

  // --- best-sentence highlighting --------------------------------------------------
  function triggerWords(j) {
    var m;
    if (j.rule === "dropped_conjunct" && (m = /conjoins '([^']+)'/.exec(j.reason))) return [m[1]];
    if (j.rule === "absolute_vs_conditional" && (m = / vs '([^']+)'\)/.exec(j.reason))) return [m[1]];
    if (j.rule === "negation_mismatch" || j.rule === "absolute_vs_conditional") return E.NEGATION_WORDS;
    return [];
  }

  function renderSentence(node, sentence, claimTokens, triggers) {
    clear(node);
    var trig = new Set(triggers);
    sentence.split(/([A-Za-z0-9]+)/).forEach(function (part, i) {
      if (i % 2 === 0) { if (part) node.appendChild(document.createTextNode(part)); return; }
      var low = part.toLowerCase();
      if (trig.has(low)) node.appendChild(el("mark", "trig", part));
      else if (claimTokens.has(E.stem(low))) node.appendChild(el("mark", "hit", part));
      else node.appendChild(document.createTextNode(part));
    });
  }

  // --- verdict ---------------------------------------------------------------------
  function run() {
    var c = claim.value, p = passage.value;
    var out = $("result");
    if (!c.trim() || !p.trim()) {
      out.hidden = true;
      $("empty").hidden = false;
      return;
    }
    $("empty").hidden = true;
    out.hidden = false;

    var j = E.judgeSupport(c, p);
    out.setAttribute("data-verdict", j.verdict);
    $("verdict").textContent = VERDICT_LABEL[j.verdict];
    $("grade").textContent = j.support;
    $("explain").textContent = EXPLAIN[j.rule];
    $("reason").textContent = j.reason;

    var pctText = E.pct0(j.coverage);
    $("cov-fill").style.width = Math.min(100, j.coverage * 100) + "%";
    $("cov-num").textContent = pctText;

    var miss = $("missing");
    clear(miss);
    if (j.missing.length) j.missing.forEach(function (w) { miss.appendChild(el("span", "tok", w)); });
    else miss.appendChild(el("span", "none", "none"));

    renderSentence($("sentence"), j.sentence, E.contentTokens(c), triggerWords(j));

    var trace = $("trace");
    clear(trace);
    var reached = true;
    RULES.forEach(function (r, i) {
      var fired = r[0] === j.rule;
      var li = el("li", fired ? "fired" : reached ? "passed" : "skipped");
      li.appendChild(el("span", "step", String(i + 1)));
      li.appendChild(el("span", "rname", r[1]));
      li.appendChild(el("span", "rgrade", fired ? "→ " + r[2] : reached ? "no" : "not reached"));
      trace.appendChild(li);
      if (fired) reached = false;
    });
  }

  var timer = null;
  function soon() {
    clearTimeout(timer);
    Array.prototype.forEach.call(chips.children, function (ch) { ch.classList.remove("on"); });
    timer = setTimeout(run, 120);
  }
  claim.addEventListener("input", soon);
  passage.addEventListener("input", soon);
  $("clear").addEventListener("click", function () {
    claim.value = ""; passage.value = "";
    Array.prototype.forEach.call(chips.children, function (ch) { ch.classList.remove("on"); });
    run();
    claim.focus();
  });

  if (chips.firstChild) chips.firstChild.click();
  else run();
})();
