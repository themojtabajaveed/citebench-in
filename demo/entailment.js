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

  // Negations that do not deny the claim around them (_neutral_negation):
  // "not only", "no doubt" / "without any hesitation" (a word of doubt within
  // AFFIRM_WINDOW tokens after "no" / "without"), "cannot be denied", and
  // "nothing but", "nothing short of", "none other than".
  var AFFIRM_WINDOW = 3;
  var DOUBT_NOUNS = new Set(["doubt", "doubts", "hesitation"]);
  var DOUBT_PARTICIPLES = new Set([
    "denied", "disputed", "doubted", "gainsaid", "overemphasised", "overemphasized",
    "overstated", "questioned"]);
  var RESTRICTIVE_AFTER_NOTHING = new Set(["but", "short", "less", "other", "else"]);

  function neutralNegation(toks, i) {
    var t = toks[i];
    var nxt = i + 1 < toks.length ? toks[i + 1] : "";
    if (t === "not" && nxt === "only") return true;
    if (t === "no" || t === "without") {
      var win = toks.slice(i + 1, i + 1 + AFFIRM_WINDOW);
      if (win.some(function (w) { return DOUBT_NOUNS.has(w); })) return true;
    }
    if ((t === "not" || t === "cannot") && nxt === "be" && i + 2 < toks.length &&
        DOUBT_PARTICIPLES.has(toks[i + 2])) return true;
    if (t === "nothing" && RESTRICTIVE_AFTER_NOTHING.has(nxt)) return true;
    if (t === "none" && nxt === "other" && i + 2 < toks.length && toks[i + 2] === "than") return true;
    return false;
  }

  function negationTokens(text) {
    var toks = tok(String(text || "").replace(CASE_NUMBER_NO, " "));
    return toks.map(function (t, i) {
      return NEGATIONS.has(t) && neutralNegation(toks, i) ? "" : t;
    });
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

  // How far a negation reaches (_negation_reach): the next NEGATION_SCOPE
  // content words, not counting capitalised words and numbers.
  var NEGATION_SCOPE = 5;
  var CAPITALISED = /^[^A-Za-z0-9]*[A-Z]/;
  var WS_SPLIT = new RegExp("[" + PY_WS + "]+");

  function pySplit(s) { return s.split(WS_SPLIT).filter(function (x) { return x; }); }

  function negationReach(sentence) {
    var words = [];
    pySplit(String(sentence || "").replace(CASE_NUMBER_NO, " ")).forEach(function (w) {
      var cap = CAPITALISED.test(w);
      tok(w).forEach(function (t) { words.push([t, cap]); });
    });
    var toks = words.map(function (x) { return x[0]; });
    var reach = new Set();
    for (var i = 0; i < toks.length; i++) {
      if (!NEGATIONS.has(toks[i]) || neutralNegation(toks, i)) continue;
      var seen = 0;
      for (var j = i + 1; j < words.length; j++) {
        if (seen >= NEGATION_SCOPE) break;
        var t2 = words[j][0];
        if (STOPWORDS.has(t2) || NEGATIONS.has(t2)) continue;
        reach.add(stem(t2));
        if (!words[j][1] && !isDigits(t2)) seen++;
      }
    }
    return reach;
  }

  // Rule A, negation across sentences (_negated_elsewhere): only when the
  // proposition is not negated, and only for a word that a negation reaches.
  function negatedElsewhere(proposition, prop, sents, best) {
    if (negated(proposition)) return null;
    var lacking = minus(prop, contentTokens(best));
    var skip = sents.indexOf(best);
    // the other sentence that holds the most lacking words (the first of equals)
    var source = null, most = 0;
    for (var k = 0; k < sents.length; k++) {
      if (k === skip) continue;
      var n = intersect(lacking, contentTokens(sents[k])).size;
      if (n > most) { source = sents[k]; most = n; }
    }
    if (source === null) return null;
    var held = sorted(intersect(intersect(lacking, contentTokens(source)), negationReach(source)));
    return held.length ? held[0] : null;
  }

  // _PART_BREAK: ", and that", " and that", ";", ", but", ", while", ", whereas".
  var S_ = "[" + PY_WS + "]";
  var PART_BREAK = new RegExp(
    "," + S_ + "*[Aa][Nn][Dd]" + S_ + "+[Tt][Hh][Aa][Tt]" + S_ + "+|" + S_ +
    "+[Aa][Nn][Dd]" + S_ + "+[Tt][Hh][Aa][Tt]" + S_ + "+|;" + S_ + "*" +
    "|," + S_ + "*(?:[Bb][Uu][Tt]|[Ww][Hh][Ii][Ll][Ee]|[Ww][Hh][Ee][Rr][Ee][Aa][Ss])" + S_ + "+");
  var MIN_PART_WORDS = 3;

  function parts(proposition) {
    var ps = String(proposition).split(PART_BREAK).filter(function (x) { return pyStrip(x); });
    if (ps.length < 2 || ps.some(function (x) { return contentTokens(x).size < MIN_PART_WORDS; })) {
      return [proposition];
    }
    return ps;
  }

  // max(sents, key=lambda s: (len(ptoks & content_tokens(s)), -len(s)))
  function bestSentence(ptoks, sents) {
    var best = null, bestK1 = 0, bestK2 = 0;
    sents.forEach(function (s) {
      var k1 = intersect(ptoks, contentTokens(s)).size, k2 = -pyLen(s);
      if (best === null || k1 > bestK1 || (k1 === bestK1 && k2 > bestK2)) {
        best = s; bestK1 = k1; bestK2 = k2;
      }
    });
    return best;
  }

  // _polarity_checks: [proposition text, paragraph sentence, where] for rule 2.
  function polarityChecks(proposition, best, sents) {
    var ps = parts(proposition);
    var keys = [], groups = new Map();
    ps.forEach(function (p) {
      var s = bestSentence(contentTokens(p), sents);
      if (!groups.has(s)) { groups.set(s, []); keys.push(s); }
      groups.get(s).push(p);
    });
    if (keys.length < 2) return [[proposition, best, ""]];
    return keys.map(function (s, k) {
      return [groups.get(s).join(" "), s, " for part " + (k + 1) + " of " + keys.length +
              " of the proposition"];
    });
  }

  // --- rule B: numbers and what they go with (_mentions, _misbound_number) ------

  var NUMBER_CONTEXT = 3;
  var NUMBER_WORDS = {};
  words("zero one two three four five six seven eight nine ten eleven twelve thirteen " +
        "fourteen fifteen sixteen seventeen eighteen nineteen").forEach(function (w, i) {
    NUMBER_WORDS[w] = i;
  });
  words("twenty thirty forty fifty sixty seventy eighty ninety").forEach(function (w, i) {
    NUMBER_WORDS[w] = 10 * (i + 2);
  });
  var MULTIPLIERS = {
    hundred: 100, thousand: 1000, lakh: 100000, lakhs: 100000, lac: 100000, lacs: 100000,
    crore: 10000000, crores: 10000000, million: 1000000, billion: 1000000000
  };
  var MONTHS = {};
  words("january february march april may june july august september october november " +
        "december").forEach(function (m, i) { MONTHS[m] = i + 1; });
  var CURRENCY = new Set(["rs", "rupees", "rupee", "inr"]);
  var NUMBER_LABELS = new Set(words(
    "section sections article articles para paras paragraph paragraphs rule rules clause clauses " +
    "order no nos item items schedule chapter regulation regulations form exhibit"));
  var NUMBER_NOISE = new Set(["only", "st", "nd", "rd", "th", "percent", "per"]);
  var NUMBER_TOKEN = new RegExp(
    "(?<![a-z0-9])[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}(?![0-9])" +
    "|(?<![a-z0-9])[0-9]{1,3}(?:,[0-9]{2})*,[0-9]{3}(?![0-9])" +
    "|(?<![a-z0-9])[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])" +
    "|[0-9]+(?:\\.[0-9]+)?(?:st|nd|rd|th)?(?![a-z0-9])" +
    "|[a-z0-9]+", "g");

  function has(obj, k) { return Object.prototype.hasOwnProperty.call(obj, k); }
  function isNumberWord(t) { return has(NUMBER_WORDS, t) || has(MULTIPLIERS, t); }
  function isContextWord(t) {
    return t.length > 1 && /^[a-z]+$/.test(t) && !STOPWORDS.has(t) && !NEGATIONS.has(t) && !isNumberWord(t) &&
      !has(MONTHS, t) && !CURRENCY.has(t) && !NUMBER_NOISE.has(t);
  }

  function numberTokens(text) {
    var t = String(text || "").split("₹").join(" rs ").split("%").join(" percent ").toLowerCase();
    return t.split("per cent").join("percent").match(NUMBER_TOKEN) || [];
  }

  function plainNumber(t) {
    t = t.replace(/(?:st|nd|rd|th)$/, "");
    if (/^[0-9]+(?:,[0-9]+)*$/.test(t)) return BigInt(t.split(",").join("")).toString();
    if (/^[0-9]+\.[0-9]+$/.test(t)) return t;
    return null;
  }

  function pad(n, w) { var s = String(n); while (s.length < w) s = "0" + s; return s; }
  function dateValue(d, m, y) {
    if (d >= 1 && d <= 31 && m >= 1 && m <= 12) return pad(y, 4) + "-" + pad(m, 2) + "-" + pad(d, 2);
    return null;
  }

  function mentions(sentence) {
    var toks = numberTokens(sentence);
    var raw = [], i = 0, m, v;
    while (i < toks.length) {
      var t = toks[i];
      if ((m = /^([0-9]{1,2})[./-]([0-9]{1,2})[./-]([0-9]{4})$/.exec(t))) {
        v = dateValue(parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10));
        if (v) raw.push([i, i, v, "date"]);
        i += 1;
        continue;
      }
      v = plainNumber(t);
      if (v !== null) {
        if (i + 2 < toks.length && has(MONTHS, toks[i + 1]) && /^[0-9]{4}$/.test(toks[i + 2]) &&
            v.indexOf(".") < 0) {
          var dv = dateValue(parseInt(v, 10), MONTHS[toks[i + 1]], parseInt(toks[i + 2], 10));
          if (dv) { raw.push([i, i + 2, dv, "date"]); i += 3; continue; }
        }
        var end = i;
        if (v.indexOf(".") < 0 && !/[a-z]$/.test(t) && i + 1 < toks.length &&
            has(MULTIPLIERS, toks[i + 1])) {
          v = (BigInt(v) * BigInt(MULTIPLIERS[toks[i + 1]])).toString();
          end = i + 1;
        }
        raw.push([i, end, v, "num"]);
        i = end + 1;
        continue;
      }
      if (has(MONTHS, t) && i + 1 < toks.length && /^[0-9]{4}$/.test(toks[i + 1])) {
        raw.push([i, i + 1, pad(parseInt(toks[i + 1], 10), 4) + "-" + pad(MONTHS[t], 2), "date"]);
        i += 2;
        continue;
      }
      if (has(NUMBER_WORDS, t)) {
        var total = 0, cur = NUMBER_WORDS[t], j = i + 1;
        while (j < toks.length && isNumberWord(toks[j])) {
          var w = toks[j];
          if (has(NUMBER_WORDS, w)) cur += NUMBER_WORDS[w];
          else if (w === "hundred") cur *= 100;
          else { total += cur * MULTIPLIERS[w]; cur = 0; }
          j++;
        }
        raw.push([i, j - 1, String(total + cur), "word"]);
        i = j;
        continue;
      }
      i += 1;
    }

    var spans = [];
    raw.forEach(function (r) {
      var a = r[0], b = r[1], val = r[2], kind = r[3], unit = "";
      var nxt = b + 1 < toks.length ? toks[b + 1] : "";
      var prev = a > 0 ? toks[a - 1] : "";
      if (kind === "date") unit = "date";
      else if (CURRENCY.has(prev)) { unit = "rs"; a -= 1; }
      else if (NUMBER_LABELS.has(prev)) { unit = "§" + stem(prev); a -= 1; }
      else if (CURRENCY.has(nxt)) { unit = "rs"; b += 1; }
      else if (kind === "num" && a === b && /^(?:18|19|20)[0-9]{2}$/.test(toks[a])) unit = "yyyy";
      else if (nxt === "percent" || isContextWord(nxt)) { unit = stem(nxt); b += 1; }
      if (kind === "word" && !unit) return;
      if (unit && b + 2 < toks.length && toks[b + 1] === "per" && /^[a-z]+$/.test(toks[b + 2])) b += 2;
      var last = spans.length ? spans[spans.length - 1] : null;
      if (last && last[1] === a - 1 && last[2] === val && (last[3] === unit || !unit || !last[3])) {
        last[1] = b;
        last[3] = last[3] || unit;
        return;
      }
      spans.push([a, b, val, unit]);
    });

    var inside = {};
    spans.forEach(function (sp, k) { for (var j = sp[0]; j <= sp[1]; j++) inside[j] = k; });
    return spans.map(function (sp) {
      var a = sp[0], b = sp[1];
      var sides = [[], []];
      var j, ctx;
      ctx = sides[0];
      for (j = a - 1; j >= 0; j--) {
        if (has(inside, j) || ctx.length >= NUMBER_CONTEXT) break;
        if (isContextWord(toks[j])) ctx.push(stem(toks[j]));
      }
      ctx = sides[1];
      for (j = b + 1; j < toks.length; j++) {
        if (has(inside, j) || ctx.length >= NUMBER_CONTEXT) break;
        if (isContextWord(toks[j])) ctx.push(stem(toks[j]));
      }
      return { value: sp[2], unit: sp[3], text: toks.slice(a, b + 1).join(" "),
               left: sides[0], right: sides[1] };
    });
  }

  function sameValue(a, b) {
    return a === b || a.indexOf(b + "-") === 0 || b.indexOf(a + "-") === 0;
  }

  // Rule B: [anchor word, other mention, proposition mention] or null.
  function misboundNumber(proposition, sents) {
    var para = [];
    sents.forEach(function (s) { para.push.apply(para, mentions(s)); });
    var psents = sentences(proposition);
    if (!psents.length) psents = [proposition];
    var pms = [];
    psents.forEach(function (s) { pms.push.apply(pms, mentions(s)); });
    for (var a = 0; a < pms.length; a++) {
      var pm = pms[a], unit = pm.unit;
      if (!unit) {
        var units = new Set(para.filter(function (q) { return sameValue(q.value, pm.value); })
                                .map(function (q) { return q.unit; }));
        if (units.size !== 1) continue;
        unit = Array.from(units)[0];
      }
      if (!unit || unit.charAt(0) === "§" || unit === "yyyy") continue;
      var same = para.filter(function (q) { return q.unit === unit && sameValue(q.value, pm.value); });
      var other = para.filter(function (q) { return q.unit === unit && !sameValue(q.value, pm.value); });
      if (!other.length) continue;
      var anchors = pm.left.slice(0, 1).map(function (w) { return [w, "left"]; })
        .concat(pm.right.slice(0, 1).map(function (w) { return [w, "right"]; }));
      var hits = function (q) {
        return anchors.filter(function (x) {
          return (x[1] === "left" ? q.left : q.right).indexOf(x[0]) >= 0;
        }).map(function (x) { return x[0]; });
      };
      if (same.some(function (q) { return hits(q).length > 0; })) continue;
      for (var b = 0; b < other.length; b++) {
        var h = hits(other[b]);
        if (h.length) return [h[0], other[b].text, pm.text];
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

    var best = bestSentence(prop, sents);

    var pct = pct0(coverage) + " of the proposition's content words are in the paragraph";
    var numbers = sorted(Array.from(prop).filter(function (t) { return isDigits(t) && !para.has(t); }));

    if (coverage < PARTIAL_COVERAGE) {
      return judgment("DOES_NOT_SUPPORT", coverage, missing, best, "only " + pct, "low_coverage");
    }
    var checks = polarityChecks(proposition, best, sents);
    for (var k = 0; k < checks.length; k++) {
      var text = checks[k][0], pbest = checks[k][1];
      if (negated(text) !== negated(pbest)) {
        var side = negated(pbest) ? "paragraph" : "proposition";
        return judgment("DOES_NOT_SUPPORT", coverage, missing, best,
          pct + ", but only the " + side + " is negated in the best-matching sentence" + checks[k][2],
          "negation_mismatch");
      }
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
        pct + "; in the paragraph '" + misbound[0] + "' goes with '" + misbound[1] + "', " +
        "not with '" + misbound[2] + "'", "number_predicate");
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
