#!/usr/bin/env python3
"""CiteBench-IN BM25 retrieval baseline on the Delhi HC 2024 slice.

Corpus: delhi_meta_2024.parquet (Dattam Labs, CC-BY-4.0)
Queries: citebench-in_seed50_delhi_hc_real_candidates.csv
Metric: rank of the true document (matched by CNR) under BM25 (k1=1.5, b=0.75).
Pure Python, no external deps beyond pandas/pyarrow for parquet I/O.
"""
import math, re, sys
from collections import Counter, defaultdict
import pandas as pd

def tok(s):
    return re.findall(r'[a-z0-9]+', str(s).lower())

def main(meta_path='/tmp/citebench/delhi_meta_2024.parquet',
         seed_path='/downloads/citebench-in_seed50_delhi_hc_real_candidates.csv'):
    d = pd.read_parquet(meta_path, columns=['title', 'cnr', 'judge'])
    docs = [(tok(r['title']) + tok(r['cnr']) + tok(r['judge'])) for _, r in d.iterrows()]
    cnrs = d['cnr'].tolist()

    N = len(docs)
    dfreq = defaultdict(int)
    tfs = []
    for doc in docs:
        tf = Counter(doc)
        tfs.append(tf)
        for t in tf: dfreq[t] += 1
    avgdl = sum(len(x) for x in docs) / N
    k1, b = 1.5, 0.75

    def score(qt, i):
        tf = tfs[i]; dl = len(docs[i]); s = 0.0
        for t in qt:
            f = tf.get(t, 0)
            if not f: continue
            idf = math.log((N - dfreq[t] + 0.5) / (dfreq[t] + 0.5) + 1)
            s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
        return s

    seed = pd.read_csv(seed_path)
    top1 = top5 = top20 = miss = 0
    detail = []
    for _, r in seed.iterrows():
        parties = str(r['parties'])
        q = tok(re.sub(r'^\S+/\S+/\d{4} of ', '', parties))
        scores = sorted(range(N), key=lambda i: -score(q, i))[:20]
        truth = [i for i, c in enumerate(cnrs) if c == r['cnr']]
        rank = None
        if truth:
            t = truth[0]
            if t in scores: rank = scores.index(t) + 1
        if rank == 1: top1 += 1
        if rank and rank <= 5: top5 += 1
        if rank and rank <= 20: top20 += 1
        if rank is None: miss += 1
        detail.append((r['item_id'], rank if rank else 'MISS'))
    n = len(seed)
    print(f'queries: {n}')
    print(f'top-1: {top1} ({top1/n:.0%})  top-5: {top5} ({top5/n:.0%})  top-20: {top20} ({top20/n:.0%})  miss: {miss}')
    for item, rank in detail:
        print(f'  {item}: rank {rank}')

if __name__ == '__main__':
    main(*sys.argv[1:])
