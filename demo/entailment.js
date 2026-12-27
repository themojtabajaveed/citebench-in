/*
 * citebench-in entailment rules: a JavaScript port of judge_support in
 * citebench/rag.py (and tok in citebench/resolver.py).
 *
 * The port is meant to behave identically to the Python, input for input:
 * same support grade, coverage, missing words, best-matching sentence and
 * reason string. tests/js/entailment_conformance.js checks it against
 * tests/fixtures/entailment_conformance.json, which
 * `python -m scripts.gen_entailment_conformance` writes from the Python judge.
 * If you change the rules in rag.py, change them here too and regenerate.
 *
 * Python semantics reproduced by hand where JavaScript differs:
 * - `\s` and str.strip(): Python's whitespace set (PY_WS), not JavaScript's.
 * - len(str): code points, not UTF-16 code units.
 * - format(x, ".0%"): x * 100 rounded half to even, not half up.
 * - max(seq, key=...): the first of equal maxima.
 *
 * No dependencies, no network. Works as a browser <script> and as a Node module.
 */
(function (root) {
  "use strict";

  // Python's str.isspace() set, which is also what `\s` and str.strip() use.
  var PY_WS = "\\t\\n\\v\\f\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a" +
              "\\u2028\\u2029\\u202f\\u205f\\u3000";
  var WS_RE = new RegExp("^[" + PY_WS + "]$");
  var STRIP_RE = new RegExp("^[" + PY_WS + "]+|[" + PY_WS + "]+$", "g");

  function words(s) { return s.trim().split(/\s+/); }

  // --- citebench/resolver.py -----------------------------------------------------

  function tok(s) {
    var m = String(s || "").toLowerCase().match(/[a-z0-9]+/g);
    return m || [];
  }

  // --- citebench/rag.py ----------------------------------------------------------

  var STOPWORDS = new Set(words(
    "a an the and or but if of to in on at by for with from as into onto upon over under " +
    "about after before between during within against this that these those it its is " +
    "are was were be been being has have had do does did shall will would should may might " +
    "must can could which who whom whose what when where while there their them they he she " +
    "his her him we our us i you your any all each such so than then also very same other"));
  var NEGATIONS = new Set(words(
    "not no never nor neither none nothing nobody cannot without didn doesn don isn wasn " +
    "weren aren hasn haven hadn won wouldn shouldn couldn"));
  var SCOPE_RESTRICTORS = new Set(["only", "solely", "merely", "exclusively", "just"]);
  var ABSOLUTE_NEGATORS = new Set(["never", "always", "every", "none", "no"]);
  var CONDITIONAL_MARKERS = new Set([
    "if", "however", "unless", "except", "provided", "subject",
    "notwithstanding", "although", "though"]);
  var SUPPORTS_COVERAGE = 0.8;
  var PARTIAL_COVERAGE = 0.5;
  var ABBREV = new Set(words(
    "v vs ors anr no nos rs sr jr adv advs dr mr ms mrs smt shri sh hon ltd pvt co corp " +
    "art arts sec secs s ss cl r rr o ch para paras vol ed etc viz ie eg i e al cf j jj cj"));

  function pyStrip(s) { return s.replace(STRIP_RE, ""); }
  function pyLen(s) { var n = 0; for (var _ of s) n++; return n; }  // code points
  function isDigits(t) { return /^[0-9]+$/.test(t); }              // str.isdigit on a token
  function sorted(it) { return Array.from(it).sort(); }            // tokens are ASCII
  function setOf(arr) { return new Set(arr); }
  function intersect(a, b) {
    var out = new Set();
    a.forEach(function (x) { if (b.has(x)) out.add(x); });
    return out;
  }
  function minus(a, b) {
    var out = new Set();
    a.forEach(function (x) { if (!b.has(x)) out.add(x); });
    return out;
  }

  // format(x, ".0%"): CPython multiplies by 100 in floating point, then rounds the
  // exact binary value half to even (12.5 -> "12", 37.5 -> "38").
  function pct0(x) {
    var v = x * 100;
    var f = Math.floor(v);
    var d = v - f;                       // exact for 0 <= v <= 100
    var n = d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1);
    return n + "%";
  }

  function stem(t) {
    var sufs = ["ing", "ed", "es", "s"];
    for (var i = 0; i < sufs.length; i++) {
      var suf = sufs[i];
      if (t.length > suf.length + 3 && t.slice(-suf.length) === suf) return t.slice(0, -suf.length);
    }
    return t;
  }

  function contentTokens(text) {
    var out = new Set();
    tok(text).forEach(function (t) {
      if (!STOPWORDS.has(t) && !NEGATIONS.has(t)) out.add(stem(t));
    });
    return out;
  }

  // _CASE_NUMBER_NO: the "No." of a case or party number ("CRLM No.67668",
  // "respondent No. 1", "Diary No 11805") is not the word "no".
  var CASE_NUMBER_NO = new RegExp(
    "(?<![A-Za-z0-9_])[Nn][Oo](?:\\([Ss]\\))?\\.[" + PY_WS + "]*(?=[0-9])" +
    "|(?<=[A-Za-z0-9)\\]])[" + PY_WS + "]+N[Oo](?:\\([Ss]\\))?[" + PY_WS + "]+(?=[0-9])", "g");

  function negationTokens(text) {
    return tok(String(text || "").replace(CASE_NUMBER_NO, " "));
  }

  function negated(text) {
    return negationTokens(text).some(function (t) { return NEGATIONS.has(t); });
  }

  var SENT_BREAK = new RegExp("[.;?!][" + PY_WS + "]+(?=[A-Z(\"“‘'])", "g");
  var PREV_WORD = /([A-Za-z]+)\.$/;

  function sentences(text) {
    var out = [], start = 0, m;
    SENT_BREAK.lastIndex = 0;
    while ((m = SENT_BREAK.exec(text)) !== null) {
      var end = m.index + m[0].length;
      var prev = PREV_WORD.exec(text.slice(start, m.index + 1));
      if (prev && (ABBREV.has(prev[1].toLowerCase()) || prev[1].length === 1)) continue;
      out.push(pyStrip(text.slice(start, end)));
      start = end;
    }
    out.push(pyStrip(text.slice(start)));
    return out.filter(function (x) { return x; });
  }

  function scopeRestricted(proposition, paragraph) {
    var extra = minus(intersect(setOf(tok(proposition)), SCOPE_RESTRICTORS), setOf(tok(paragraph)));
    return extra.size ? sorted(extra)[0] : null;
  }

  function absoluteVsConditional(proposition, bestSentence) {
    var absolutes = intersect(setOf(negationTokens(proposition)), ABSOLUTE_NEGATORS);
    var conditionals = intersect(setOf(tok(bestSentence)), CONDITIONAL_MARKERS);
    if (absolutes.size && conditionals.size) {
      return "'" + sorted(absolutes)[0] + "' vs '" + sorted(conditionals)[0] + "'";
    }
    return null;
  }

  function droppedConjunct(proposition, bestSentence) {
    var stoks = tok(bestSentence);
    var ptoks = setOf(tok(proposition));
    for (var i = 0; i < stoks.length; i++) {
      if (stoks[i] !== "and" || i === 0 || i >= stoks.length - 1) continue;
      var before = stoks[i - 1], after = stoks[i + 1];
      if (!(isDigits(before) || isDigits(after))) continue;
      var bIn = ptoks.has(before), aIn = ptoks.has(after);
      if (bIn !== aIn) return !bIn ? before : after;
    }
    return null;
  }

  // Rule A, negation across sentences (_negated_elsewhere): only when the
  // proposition is not negated.
  function negatedElsewhere(proposition, prop, sents, best) {
    if (negated(proposition)) return null;
    var lacking = minus(prop, contentTokens(best));
    var skip = sents.indexOf(best);
    for (var k = 0; k < sents.length; k++) {
      if (k === skip) continue;
      var held = sorted(intersect(lacking, contentTokens(sents[k])));
      if (held.length && negated(sents[k])) return held[0];
    }
    return null;
  }

  // _CLAUSE_BREAK: "while", "whereas", ";" and ", and".
  var CLAUSE_BREAK = new RegExp(
    "(?<![A-Za-z0-9_])(?:[Ww][Hh][Ii][Ll][Ee]|[Ww][Hh][Ee][Rr][Ee][Aa][Ss])(?![A-Za-z0-9_])" +
    "|;|,[" + PY_WS + "]+[Aa][Nn][Dd](?![A-Za-z0-9_])");

  function clauses(text) { return String(text).split(CLAUSE_BREAK); }

  function neighbours(tokens, i) {
    var out = [];
    var j;
    for (j = i - 1; j >= 0; j--) {
      if (!STOPWORDS.has(tokens[j]) && !NEGATIONS.has(tokens[j]) && !isDigits(tokens[j])) {
        out.push(stem(tokens[j])); break;
      }
    }
    for (j = i + 1; j < tokens.length; j++) {
      if (!STOPWORDS.has(tokens[j]) && !NEGATIONS.has(tokens[j]) && !isDigits(tokens[j])) {
        out.push(stem(tokens[j])); break;
      }
    }
    return out;
  }

  // Rule B, a number bound to its predicate (_misbound_number): [word, number] or null.
  function misboundNumber(proposition, sents) {
    var pclauses = clauses(proposition).map(tok);
    var nums = new Set();
    pclauses.forEach(function (c) { c.forEach(function (t) { if (isDigits(t)) nums.add(t); }); });
    var numbers = sorted(nums);
    for (var a = 0; a < numbers.length; a++) {
      var n = numbers[a];
      var words = [];
      pclauses.forEach(function (c) {
        c.forEach(function (t, i) { if (t === n) words.push.apply(words, neighbours(c, i)); });
      });
      for (var b = 0; b < sents.length; b++) {
        var cl = clauses(sents[b]).map(tok);
        var own = cl.filter(function (c) { return c.indexOf(n) >= 0; });
        if (!own.length) continue;
        var mine = new Set();
        own.forEach(function (c) { contentTokens(c.join(" ")).forEach(function (x) { mine.add(x); }); });
        var others = cl.filter(function (c) { return c.indexOf(n) < 0 && c.some(isDigits); })
                       .map(function (c) { return contentTokens(c.join(" ")); });
        for (var w = 0; w < words.length; w++) {
          var word = words[w];
          if (!mine.has(word) && others.some(function (o) { return o.has(word); })) return [word, n];
        }
      }
    }
    return null;
  }

  // Which rule decided, and the demo's five-way verdict for it.
  var VERDICT_OF_RULE = {
    supports: "entailed",
    scope_restricted: "scope_restricted",
    absolute_vs_conditional: "absolute_vs_conditional",
    dropped_conjunct: "dropped_conjunct",
    number_predicate: "neutral",
    low_coverage: "neutral",
    negation_mismatch: "neutral",
    negation_other_sentence: "neutral",
    partial_coverage: "neutral"
  };

  function judgment(support, coverage, missing, best, reason, rule) {
    return {
      support: support, coverage: coverage, missing: missing, sentence: best,
      reason: reason, rule: rule, verdict: VERDICT_OF_RULE[rule]
    };
  }

  function judgeSupport(proposition, paragraph) {
    var prop = contentTokens(proposition);
    var para = contentTokens(paragraph);
    var found = intersect(prop, para);
    var coverage = prop.size ? found.size / prop.size : 0.0;
    var missing = sorted(minus(prop, para));
    var sents = sentences(paragraph);
    if (!sents.length) sents = [paragraph];

    // max(sents, key=lambda s: (len(prop & content_tokens(s)), -len(s)))
    var best = null, bestK1 = 0, bestK2 = 0;
    sents.forEach(function (s) {
      var k1 = intersect(prop, contentTokens(s)).size, k2 = -pyLen(s);
      if (best === null || k1 > bestK1 || (k1 === bestK1 && k2 > bestK2)) {
        best = s; bestK1 = k1; bestK2 = k2;
      }
    });

    var pct = pct0(coverage) + " of the proposition's content words are in the paragraph";
    var numbers = sorted(Array.from(prop).filter(function (t) { return isDigits(t) && !para.has(t); }));

    if (coverage < PARTIAL_COVERAGE) {
      return judgment("DOES_NOT_SUPPORT", coverage, missing, best, "only " + pct, "low_coverage");
    }
    if (negated(proposition) !== negated(best)) {
      var side = negated(best) ? "paragraph" : "proposition";
      return judgment("DOES_NOT_SUPPORT", coverage, missing, best,
        pct + ", but only the " + side + " is negated in the best-matching sentence",
        "negation_mismatch");
    }
    var word = negatedElsewhere(proposition, prop, sents, best);
    if (word) {
      return judgment("DOES_NOT_SUPPORT", coverage, missing, best,
        pct + ", but only the paragraph is negated, in the sentence that holds '" + word + "'",
        "negation_other_sentence");
    }

    var scope = scopeRestricted(proposition, paragraph);
    if (scope) {
      return judgment("PARTIAL", coverage, missing, best,
        pct + "; proposition restricts scope with '" + scope + "' absent from the paragraph",
        "scope_restricted");
    }

    if (negated(proposition) && negated(best)) {
      var absCond = absoluteVsConditional(proposition, best);
      if (absCond) {
        return judgment("PARTIAL", coverage, missing, best,
          pct + "; proposition uses an absolute (" + absCond + ") but the paragraph qualifies it",
          "absolute_vs_conditional");
      }
    }

    var misbound = misboundNumber(proposition, sents);
    if (misbound) {
      return judgment("PARTIAL", coverage, missing, best,
        pct + "; in the paragraph '" + misbound[0] + "' sits in another number's clause, " +
        "not in the clause of " + misbound[1], "number_predicate");
    }

    var dropped = droppedConjunct(proposition, best);
    if (dropped) {
      return judgment("PARTIAL", coverage, missing, best,
        pct + "; paragraph conjoins '" + dropped + "' which the proposition drops",
        "dropped_conjunct");
    }

    if (coverage < SUPPORTS_COVERAGE || numbers.length) {
      var why = numbers.length ? "number(s) " + numbers.join(", ") + " not in the paragraph"
                               : "some words missing";
      return judgment("PARTIAL", coverage, missing, best, pct + "; " + why, "partial_coverage");
    }
    return judgment("SUPPORTS", coverage, missing, best, pct, "supports");
  }

  var api = {
    judgeSupport: judgeSupport,
    sentences: sentences,
    contentTokens: contentTokens,
    stem: stem,
    tok: tok,
    NEGATION_WORDS: Array.from(NEGATIONS),
    isPyWhitespace: function (ch) { return WS_RE.test(ch); },
    pct0: pct0,
    VERDICT_OF_RULE: VERDICT_OF_RULE,
    SUPPORTS_COVERAGE: SUPPORTS_COVERAGE,
    PARTIAL_COVERAGE: PARTIAL_COVERAGE
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CitebenchEntailment = api;
})(this);
