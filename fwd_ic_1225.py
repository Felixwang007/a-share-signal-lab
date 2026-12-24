#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fwd_ic_1225.py — split the "fundamental" pillar's forward IC into its two halves.

For every evaluation date t, score each name with the shipped rule
(price tier + 10-day volatility band) and correlate with close[t+5]/close[t]-1.
Reports the full score, the price tier alone, and the volatility point alone,
each with a naive t over all overlapping windows and an independent t over
every 5th window.

Usage:
    python3 fwd_ic_1225.py HIST.json [--horizon 5] [--out result.json]
"""
import argparse
import json
import math
import statistics
import time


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


def sp(x, y):
    if len(x) < 50:
        return None
    xs, ys = ranks(x), ranks(y)
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return num / den if den else None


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
    ap.add_argument('--horizon', type=int, default=5)
    ap.add_argument('--out')
    a = ap.parse_args()

    H = json.load(open(a.hist, encoding='utf-8'))['history']
    by_date = {}
    for code, bars in H.items():
        for k, b in enumerate(bars):
            by_date.setdefault(b['date'], {})[code] = k
    dates = sorted(by_date)

    series = {'f': [], 'price_pts': [], 'vol_pts': [], 'negprice': []}
    for di, dt in enumerate(dates):
        if di < 12 or di + a.horizon >= len(dates):
            continue
        cols = {k: [] for k in ('f', 'price_pts', 'vol_pts', 'negprice', 'fwd')}
        for code, k in by_date[dt].items():
            bars = H[code]
            if k < 10 or k + a.horizon >= len(bars):
                continue
            c = [b['close'] for b in bars][k - 9:k + 1]
            m = sum(c) / 10
            if not m:
                continue
            vol = statistics.stdev(c) / m * 100
            p = bars[k]['close']
            pp = 2 if p < 10 else (1 if p < 30 else 0)
            vp = 1 if 1 < vol < 4 else 0
            cols['f'].append(pp + vp)
            cols['price_pts'].append(pp)
            cols['vol_pts'].append(vp)
            cols['negprice'].append(-p)
            cols['fwd'].append((bars[k + a.horizon]['close'] / p - 1) * 100)
        if len(cols['f']) < 200:
            continue
        for key in ('f', 'price_pts', 'vol_pts', 'negprice'):
            ic = sp(cols[key], cols['fwd'])
            if ic is not None:
                series[key].append((dt, ic))

    out = {}
    for key, pts in series.items():
        out[key] = {'overlap_all': summ(pts, 1), 'non_overlap': summ(pts, a.horizon)}
        print(key, json.dumps(out[key]))

    res = {'generated': time.strftime('%Y-%m-%d %H:%M:%S'), 'horizon_days': a.horizon,
           'date_range': [dates[0], dates[-1]], 'results': out}
    if a.out:
        json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', a.out)


if __name__ == '__main__':
    main()
