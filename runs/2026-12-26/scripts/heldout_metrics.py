"""Recompute every held-out (batch 13) and DEV (batch 7) figure in the held-out
report from the harness itself (scripts.run_rag_eval.run), offline, from the cache.
usage (from the repo root):  python ../../my_scripts/heldout_metrics.py SC.jsonl CACHE OUT.json [HC.jsonl ...]"""
import json, math, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, ".")
from citebench.labeller import Label, Support
from citebench.resolver import MetadataIndex
from scripts.run_rag_eval import TextSource, run

sc, cache, out = sys.argv[1:4]
hcs = [MetadataIndex.from_jsonl(p) for p in sys.argv[4:]]
outs = run(MetadataIndex.from_jsonl(sc), hcs, source=TextSource(cache, offline=True))

def num(o): return int(o.item.item_id.rsplit("-", 1)[1])
def wilson(k, n, z=1.959963984540054):
    p = k / n; d = 1 + z*z/n; c = (p + z*z/(2*n)) / d
    h = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return round(100*(c-h)), round(100*(c+h))

def block(sel):
    n = len(sel)
    exact = sum(o.verdict.support.support is o.gold_grade for o in sel)
    sup = sum((o.verdict.support.support is Support.SUPPORTS) == (o.gold_grade is Support.SUPPORTS) for o in sel)
    agree = sum(o.agrees for o in sel)
    pr = {}
    for lab in (Label.UNSUPPORTED, Label.REAL_OK):
        tp = sum(o.decision.label is lab and o.item.label is lab for o in sel)
        pred = sum(o.decision.label is lab for o in sel); gold = sum(o.item.label is lab for o in sel)
        pr[lab.value] = {"tp": tp, "pred": pred, "gold": gold}
    conf = Counter((o.gold_grade.value, o.verdict.support.support.value) for o in sel)
    return {"n": n,
            "exact": [exact, wilson(exact, n)], "supported_vs_not": [sup, wilson(sup, n)],
            "label_agree": [agree, wilson(agree, n)], "prec_recall": pr,
            "confusion": {f"{g}->{j}": c for (g, j), c in sorted(conf.items())},
            "gold_labels": dict(Counter(o.item.label.value for o in sel)),
            "gold_grades": dict(Counter(o.gold_grade.value for o in sel)),
            "fetched": sum(o.fetchable for o in sel),
            "right_case": sum(o.right_case for o in sel),
            "existence_right": sum(bool(o.existence_right) for o in sel),
            "bm25_top1": sum(o.para_rank == 1 for o in sel),
            "bm25_ranks_not1": {o.item.item_id: o.para_rank for o in sel if o.para_rank != 1},
            "quote_found": sum(bool(o.quote_found) for o in sel),
            "quote_not_found": [o.item.item_id for o in sel if o.quote_found is False],
            "negation_fired": [o.item.item_id for o in sel if "negated" in o.verdict.support.reason],
            "items": [{"id": o.item.item_id, "case": o.verdict.record.title if o.verdict.record else None,
                       "gold_label": o.item.label.value, "gold_grade": o.gold_grade.value,
                       "judged": o.verdict.support.support.value, "label": o.decision.label.value,
                       "coverage": o.verdict.support.coverage, "rank": o.para_rank,
                       "reason": o.verdict.support.reason} for o in sel]}

held = [o for o in outs if o.item.item_id.startswith("CBIN-S-") and 528 <= num(o) <= 551]
dev = [o for o in outs if o.item.item_id.startswith("CBIN-S-") and 284 <= num(o) <= 298]
res = {"held_out": block(held), "dev": block(dev),
       "all_paragraph_items": {"n": len(outs), "label_agree": sum(o.agrees for o in outs)}}
by = {}
for o in held:
    k = o.verdict.record.title if o.verdict.record else "?"
    a, t = by.get(k, (0, 0)); by[k] = (a + o.agrees, t + 1)
res["held_out"]["by_judgment"] = by
Path(out).write_text(json.dumps(res, indent=1, default=str))
h = res["held_out"]
print({k: h[k] for k in h if k not in ("items",)})
print({k: res["dev"][k] for k in ("exact", "supported_vs_not", "label_agree", "prec_recall")})
