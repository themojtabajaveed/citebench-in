"""Whole-benchmark context figures of the held-out report (sections 2.3, 3.3, 3.4),
recomputed from the two harnesses: run_rag_eval labels the items that name a
paragraph, run_live_eval labels the rest. Offline (PDF text from the cache).
usage (repo root): python ../../my_scripts/whole_benchmark.py WORKDIR OUT.json"""
import json, math, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, ".")
from citebench.resolver import MetadataIndex
import scripts.run_live_eval as live
import scripts.run_rag_eval as rag

w = Path(sys.argv[1]); out = sys.argv[2]
sc = MetadataIndex.from_jsonl(w / "sc_all.jsonl")
bom = MetadataIndex.from_jsonl(w / "hc_bombay.jsonl")
dl = MetadataIndex.from_jsonl(w / "hc_delhi.jsonl")

def wilson(k, n, z=1.959963984540054):
    p = k / n; d = 1 + z*z/n; c = (p + z*z/(2*n)) / d
    h = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return [round(100*(c-h)), round(100*(c+h))]

lv = live.run(sc, [bom, dl])
rg = {o.item.item_id: o for o in rag.run(sc, [bom, dl], source=rag.TextSource(w / "rag_cache", offline=True))}
rows = []
for o in lv:
    r = rg.get(o.item.item_id)
    pred = (r.decision.label if r else o.decision.label)
    rows.append({"id": o.item.item_id, "split": o.item.split.value, "strength": o.item.label_strength,
                 "gold": o.item.label.value, "pred": pred.value, "stage": "run_rag_eval" if r else "run_live_eval",
                 "reason": (r.decision.reason if r else o.decision.reason) if hasattr(o.decision, "reason") else ""})
res = {"n": len(rows), "rag_items": len(rg), "live_only_agree": sum(o.agrees for o in lv)}
def agg(sel):
    k = sum(x["gold"] == x["pred"] for x in sel); return [len(sel), k, wilson(k, len(sel))]
res["by_split"] = {s: agg([x for x in rows if x["split"] == s]) for s in sorted({x["split"] for x in rows})}
res["all"] = agg(rows)
res["standard"] = agg([x for x in rows if x["strength"] == "standard"])
res["weak"] = agg([x for x in rows if x["strength"] == "weak"])
labs = sorted({x["gold"] for x in rows} | {x["pred"] for x in rows})
res["per_label"] = {l: {"gold": sum(x["gold"] == l for x in rows), "pred": sum(x["pred"] == l for x in rows),
                        "tp": sum(x["gold"] == l == x["pred"] for x in rows)} for l in labs}
dis = [x for x in rows if x["gold"] != x["pred"]]
res["disagreements"] = len(dis)
res["disagree_by_pair_strength"] = Counter(f'{x["gold"]}->{x["pred"]} [{x["strength"]}]' for x in dis)
res["disagree_items"] = dis
# 3.4 sensitivity (live eval only)
def sens(hcs):
    out_ = live.run(sc, hcs)
    cd_fi = [o for o in out_ if o.item.split.value == "court_documented" and o.item.label.value == "FAKE_INVENTED"]
    rc = [o for o in out_ if o.item.split.value == "real_candidate"]
    dh = [o for o in out_ if o.item.item_id.startswith("CBIN-DH-")]
    return {"agree": sum(o.agrees for o in out_), "n": len(out_),
            "court_FI_recall": [sum(o.agrees for o in cd_fi), len(cd_fi)],
            "real_candidate": [sum(o.agrees for o in rc), len(rc)],
            "delhi_real_orders": dict(Counter(o.decision.label.value for o in dh))}
res["sensitivity"] = {"SC+Bombay+Delhi": sens([bom, dl]), "SC+Bombay": sens([bom]), "SC only": sens([])}
Path(out).write_text(json.dumps(res, indent=1, default=str))
print(json.dumps({k: v for k, v in res.items() if k != "disagree_items"}, indent=1, default=str))
