#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
overlap_fix_1225.py — how much of a 5-day-horizon IC t-stat is just overlapping windows.

The original 11-12 pillar audit scored 587 names on 70 evaluation dates and correlated
each pillar with the next 5-day return. But date t+1 shares 4 of its 5 forward days with
date t, so 70 dates are ~14 independent observations. This script reruns the identical
audit and reports both the naive t (all 70 overlapping windows) and the independent t
(every 5th date only).

Usage:
    python3 overlap_fix_1225.py HIST.json [--bars 180] [--dates 70] [--horizon 5]
                                          [--out result.json]

HIST.json: {"history": {code: [{date, open, high, low, close, volume}, ...]}}

Result columns: n (windows used), mean_ic, sd, t, hit (% of windows with IC>0)
"""
import argparse
import json
import math
import os
import statistics
import sys
import time

# pillar_score_v2.py lives next to this script in the repo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pillar_score_v2 import tech_analysis, intel_score  # noqa: E402


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(a, b):
    if len(a) < 100:
        return None
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra))
    db = math.sqrt(sum((x - mb) ** 2 for x in rb))
    return num / (da * db) if da and db else None


def fund_pit(price, closes):
    """The shipped 'fundamental' pillar, point-in-time: price tier + 10-day vol band."""
    s = 0
    if price < 10:
        s += 2
    elif price < 30:
        s += 1
    if len(closes) >= 20:
        last10 = closes[-10:]
        m = sum(last10) / 10
        if m:
            vol = statistics.stdev(last10) / m * 100
            if 1 < vol < 4:
                s += 1
    return s


def slice_d(d, i):
    keys = ['date', 'open', 'high', 'low', 'close', 'volume']
    lo = max(0, i - 74)
    return {k: d[k][lo:i + 1] for k in keys}


def summ(pts, step):
    use = [v for _, v in pts][::step]
    m = sum(use) / len(use)
    sd = statistics.stdev(use)
    return {'n': len(use), 'mean_ic': round(m, 4), 'sd': round(sd, 4),
            't': round(m / (sd / math.sqrt(len(use))), 2),
            'hit': round(100 * sum(1 for v in use if v > 0) / len(use), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('hist')
    ap.add_argument('--bars', type=int, default=180)
    ap.add_argument('--dates', type=int, default=70)
    ap.add_argument('--horizon', type=int, default=5)
    ap.add_argument('--out')
    a = ap.parse_args()

    t0 = time.time()
    hf = json.load(open(a.hist, encoding='utf-8'))
    hist = {k: v[-a.bars:] for k, v in hf['history'].items() if len(v) >= 120}
    codes = sorted(hist)
    print('stocks', len(codes), flush=True)

    per_date = {}
    for ci, code in enumerate(codes):
        rows = hist[code]
        n = len(rows)
        start_i = max(60, n - a.horizon - a.dates)
        d_full = {k: [float(r[k]) if k != 'date' else r[k] for r in rows]
                  for k in ['date', 'open', 'high', 'low', 'close', 'volume']}
        for i in range(start_i, n - a.horizon):
            d = slice_d(d_full, i)
            t, _ = tech_analysis(d)
            it, _ = intel_score(d)
            f = fund_pit(d_full['close'][i], d_full['close'][:i + 1])
            fwd = d_full['close'][i + a.horizon] / d_full['close'][i] - 1
            per_date.setdefault(d_full['date'][i], []).append(
                {'t': t, 'i': it, 'f': f, 'total': t + it + f, 'fwd': fwd})
        if (ci + 1) % 150 == 0:
            print(' ', ci + 1, len(codes), '%.0fs' % (time.time() - t0), flush=True)

    dates = sorted(per_date)
    print('eval dates', len(dates), dates[0], dates[-1])

    res = {}
    for label, key in [('technical', 't'), ('intel', 'i'),
                       ('fundamental_pit', 'f'), ('composite_pit', 'total')]:
        pts = [(dt, spearman([r[key] for r in per_date[dt]],
                            [r['fwd'] for r in per_date[dt]])) for dt in dates]
        pts = [(dt, ic) for dt, ic in pts if ic is not None]
        res[label] = {'overlap_all': summ(pts, 1), 'non_overlap': summ(pts, a.horizon)}
        print(label, json.dumps(res[label]))

    out = {'generated': time.strftime('%Y-%m-%d %H:%M:%S'), 'source': os.path.basename(a.hist),
           'bars': a.bars, 'eval_dates': len(dates), 'date_range': [dates[0], dates[-1]],
           'horizon_days': a.horizon, 'results': res}
    if a.out:
        json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', a.out)


if __name__ == '__main__':
    main()
