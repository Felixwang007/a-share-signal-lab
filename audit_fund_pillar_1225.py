#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_fund_pillar_1225.py — what the "fundamental" pillar of pillar_score_v2.py reads,
and what happens when you replace it with real PE/PB.

Steps:
  1. Replay the shipped scorer on a history snapshot (point-in-time price -> cache).
  2. Re-derive the fundamentals score from its two actual inputs (price tier, 10-day
     coefficient of variation) and count mismatches against the shipped function.
  3. Join a PE/PB snapshot and describe the tiers: median PE/PB, % loss-making, % below book.
  4. Counterfactual: swap in a PE/PB grade, re-rank, report top-20 overlap.

Usage:
    python3 audit_fund_pillar_1225.py HIST.json SNAP.json [--out result.json]

HIST.json: {"history": {code: [{date, open, high, low, close, volume}, ...]}, "fetched_at": ...}
SNAP.json: {"stocks": {code: {"name","per","pb","mktcap","nmc","turnoverratio","changepercent"}}}
           (either a flat {code: {...}} mapping or wrapped in "stocks")
"""
import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def med(v):
    v = sorted(x for x in v if x is not None)
    return round(v[len(v) // 2], 3) if v else None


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


def spearman(x, y):
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    if len(pairs) < 10:
        return None
    xs, ys = ranks([p[0] for p in pairs]), ranks([p[1] for p in pairs])
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return round(num / den, 4) if den else None


def real_fund(r):
    """counterfactual: a PE/PB-only grade (no price tag, no volatility)"""
    pe, pb = r['per'], r['pb']
    if pe is None or pb is None or pe <= 0:
        return -1
    s = 0
    if pe < 15:
        s += 2
    elif pe < 30:
        s += 1
    if 0 < pb < 1.5:
        s += 1
    elif pb >= 3:
        s -= 1
    return s


def vol10(bars):
    c = [b['close'] for b in bars][-10:]
    m = sum(c) / len(c)
    return statistics.stdev(c) / m * 100 if m else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('hist')
    ap.add_argument('snap')
    ap.add_argument('--out')
    a = ap.parse_args()

    hf = json.load(open(a.hist, encoding='utf-8'))
    H = hf['history']
    s_raw = json.load(open(a.snap, encoding='utf-8'))
    snap = s_raw.get('stocks', s_raw)

    # a cache file shaped like stock_cache.json, from the snapshot itself (point-in-time)
    cache = {'stocks': {}, 'daily_history': {}, 'updated': hf.get('fetched_at')}
    for code, bars in H.items():
        cache['daily_history'][code] = bars
        cache['stocks'][code] = {'code': code,
                                 'name': snap.get(code, {}).get('name', ''),
                                 'price': bars[-1]['close']}
    tmp = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8')
    json.dump(cache, tmp, ensure_ascii=False)
    tmp.close()
    os.environ['QUOTE_CACHE'] = tmp.name

    import pillar_score_v2 as P

    rows = []
    for code, bars in H.items():
        if len(bars) < 26:
            continue
        d = {'date': [b['date'] for b in bars], 'open': [b['open'] for b in bars],
             'close': [b['close'] for b in bars], 'high': [b['high'] for b in bars],
             'low': [b['low'] for b in bars], 'volume': [b['volume'] for b in bars]}
        t, trea = P.tech_analysis(d)
        i, _ = P.intel_score(d)
        f, _ = P.fund_score(code)
        p = d['close'][-1]
        fp = 2 if p < 10 else (1 if p < 30 else 0)
        v = vol10(bars)
        fv = 1 if 1 < v < 4 else 0
        s = snap.get(code, {})
        rows.append({'code': code, 'name': s.get('name', ''), 'price': p,
                     'last_date': d['date'][-1], 't': t, 'f': f, 'i': i,
                     'total': t + f + i, 'f_price_pts': fp, 'f_vol_pts': fv,
                     'vol10': round(v, 3), 'per': s.get('per'), 'pb': s.get('pb'),
                     'mktcap': s.get('mktcap'), 'nmc': s.get('nmc'),
                     'signals': trea[:4]})
    print('scored', len(rows))

    dist = {}
    for r in rows:
        dist[r['f']] = dist.get(r['f'], 0) + 1
    mismatch = sum(1 for r in rows if r['f'] != r['f_price_pts'] + r['f_vol_pts'])
    print('f distribution', dict(sorted(dist.items())))
    print('f reproduced from price+vol:', len(rows) - mismatch, '/', len(rows))

    corr = {
        'f_vs_price': spearman([r['f'] for r in rows], [r['price'] for r in rows]),
        'f_vs_pe': spearman([r['f'] for r in rows], [r['per'] for r in rows]),
        'f_vs_pb': spearman([r['f'] for r in rows], [r['pb'] for r in rows]),
        'f_vs_mktcap': spearman([r['f'] for r in rows], [r['mktcap'] for r in rows]),
    }
    print('spearman', json.dumps(corr))

    buckets = {}
    for r in rows:
        b = 'price<10 (+2)' if r['price'] < 10 else ('10~30 (+1)' if r['price'] < 30 else '>=30 (+0)')
        buckets.setdefault(b, []).append(r)
    bstats = {}
    for b, g in buckets.items():
        pe = [r['per'] for r in g if r['per'] is not None]
        pb = [r['pb'] for r in g if r['pb'] is not None]
        bstats[b] = {'n': len(g), 'median_price': med([r['price'] for r in g]),
                     'median_pe': med(pe), 'median_pb': med(pb),
                     'pct_pe_le0': round(100 * sum(1 for x in pe if x <= 0) / len(pe), 1) if pe else None,
                     'pct_pb_lt1': round(100 * sum(1 for x in pb if 0 < x < 1) / len(pb), 1) if pb else None,
                     'median_mktcap_yi': round(med([r['mktcap'] for r in g]) / 10000, 1) if any(r['mktcap'] for r in g) else None}
    print(json.dumps(bstats, ensure_ascii=False, indent=1))

    rows_sorted = sorted(rows, key=lambda r: (-r['total'], r['code']))
    top20 = rows_sorted[:20]
    for n, r in enumerate(top20, 1):
        print('%2d %s %-8s %8.2f t=%+3d f=%+d i=%+3d tot=%+3d PE=%s PB=%s' %
              (n, r['code'], r['name'], r['price'], r['t'], r['f'], r['i'], r['total'],
               r['per'], r['pb']))

    for r in rows:
        r['f_real'] = real_fund(r)
        r['total_real'] = r['t'] + r['f_real'] + r['i']
    top20_v2 = sorted(rows, key=lambda r: (-r['total_real'], r['code']))[:20]
    overlap = len(set(r['code'] for r in top20) & set(r['code'] for r in top20_v2))
    print('top20 overlap after PE/PB grade:', overlap)

    out = {'generated': time.strftime('%Y-%m-%d %H:%M:%S'), 'universe': len(rows),
           'f_distribution': {str(k): v for k, v in sorted(dist.items())},
           'f_reproduced_from_price_and_vol': len(rows) - mismatch,
           'pe_le0_count': sum(1 for r in rows if (r['per'] or 0) <= 0),
           'spearman': corr, 'buckets': bstats,
           'top20': [{k: r.get(k) for k in ('code', 'name', 'price', 't', 'f', 'i', 'total',
                                            'per', 'pb', 'vol10', 'signals')} for r in top20],
           'top20_real_fund_overlap': overlap,
           'top20_real_fund': [{k: r.get(k) for k in ('code', 'name', 'price', 't', 'f_real',
                                                      'i', 'total_real', 'per', 'pb')} for r in top20_v2]}
    if a.out:
        json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', a.out)


if __name__ == '__main__':
    main()
