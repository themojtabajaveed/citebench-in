"""Compare the held-out report's Appendix A (per-item table) with a recomputed metrics JSON.
usage: python -I compare_appendix_a.py REPORT.md METRICS.json"""
import json, re, sys
rep, met = sys.argv[1], sys.argv[2]
rows = {}
for line in open(rep, encoding="utf-8"):
    m = re.match(r"\| (CBIN-S-5\d\d) \| [^|]+ \| (\w+) \| (\w+) \| (\w+) \| (\w+) \| (\d+)% \|", line)
    if m: rows[m.group(1)] = m.groups()[1:]
items = json.load(open(met))["held_out"]["items"]
bad = 0
for it in items:
    r = rows.get(it["id"])
    mine = (it["gold_label"], it["gold_grade"], it["judged"], it["label"], str(round(100 * it["coverage"])))
    if r != mine:
        bad += 1; print("DIFF", it["id"], "report", r, "rerun", mine)
print(f"{len(rows)} report rows, {len(items)} rerun items, {bad} differ")
