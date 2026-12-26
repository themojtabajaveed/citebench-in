"""Scratch step the held-out report describes (not committed in the repo):
HC metadata parquet -> the CSV form export_index reads.
parties = title; case_number = text of title before " of "; cnr, decision_date as is.
usage: python -I hc_parquet_to_csv.py OUT.csv IN1.parquet [IN2.parquet ...]"""
import csv, sys
import pandas as pd

out, ins = sys.argv[1], sys.argv[2:]
n = 0
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["parties", "case_number", "cnr", "decision_date"])
    for p in ins:
        df = pd.read_parquet(p, columns=["title", "cnr", "decision_date"])
        for t, c, d in zip(df["title"], df["cnr"], df["decision_date"]):
            t = "" if t is None else str(t)
            cn = t.split(" of ", 1)[0] if " of " in t else ""
            w.writerow([t, cn, "" if c is None else c, "" if d is None else d])
            n += 1
print(out, n, "rows")
