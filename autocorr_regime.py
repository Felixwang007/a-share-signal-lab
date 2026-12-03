#!/usr/bin/env python3
"""
autocorr_regime.py — adjacent-window cross-sectional return autocorrelation for A-shares.

Question it answers: does "the stocks that fell hardest over the last N sessions"
predict "the stocks that rise most over the next N sessions"? And if so, is that a
stable property or an artefact of crash/rebound episodes?

Data: Tencent free daily qfq bars (no key). One snapshot, so no cross-snapshot
rebase artefact.

Usage:
    python autocorr_regime.py                 # bundled 59-name sample, 6-session windows
    python autocorr_regime.py --codes my.txt  # your own universe, one 6-digit code per line
    python autocorr_regime.py --window 10     # other window length
    python autocorr_regime.py --json out.json

Output: per-window table, autocorrelation distribution, regime split, decile table.
Exit codes: 0 ok, 3 no data (nothing fetched), 2 bad usage.
"""
import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
API = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,320,qfq'


def sym(code):
    return ('sh' if code[0] == '6' else 'sz') + code


def fetch(code):
    s = sym(code)
    for attempt in range(3):
        try:
            req = urllib.request.Request(API.format(sym=s), headers=UA)
            with urllib.request.urlopen(req, timeout=15) as r:
                j = json.loads(r.read().decode('utf-8', 'ignore'))
            d = j.get('data', {}).get(s, {})
            rows = d.get('qfqday') or d.get('day') or []
            if not rows:
                return code, None
            return code, {row[0]: float(row[2]) for row in rows if len(row) >= 6}
        except Exception:
            if attempt == 2:
                return code, None
            time.sleep(0.8)
    return code, None


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            out[order[k]] = avg
        i = j + 1
    return out


def spearman(a, b):
    n = len(a)
    if n < 30:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra))
    db = math.sqrt(sum((x - mb) ** 2 for x in rb))
    return num / (da * db) if da and db else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--codes', default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   'universe_sample.txt'))
    ap.add_argument('--window', type=int, default=6)
    ap.add_argument('--min-names', type=int, default=40)
    ap.add_argument('--cache', help='offline JSON snapshot {"history": {code: [{date,close},...]}} '
                                    '— use this when the endpoint is rate-limiting you')
    ap.add_argument('--json')
    args = ap.parse_args()

    series = {}
    if args.cache:
        raw = json.load(open(args.cache, encoding='utf-8'))['history']
        for code, bars in raw.items():
            series[code] = {b['date']: float(b['close']) for b in bars}
        print(f'loaded {len(series)} names from {args.cache}', flush=True)
    else:
        if not os.path.exists(args.codes):
            print(f'no codes file: {args.codes}', file=sys.stderr)
            return 2
        codes = [ln.strip() for ln in open(args.codes) if ln.strip() and not ln.startswith('#')]
        print(f'universe {len(codes)} names, window {args.window} sessions', flush=True)
        with ThreadPoolExecutor(max_workers=8) as ex:
            for code, m in ex.map(fetch, codes):
                if m and len(m) >= 3 * args.window + 20:
                    series[code] = m
        print(f'fetched {len(series)}/{len(codes)}', flush=True)
    if len(series) < args.min_names:
        print('not enough names with history — nothing to measure (exit 3)', file=sys.stderr)
        return 3

    D = sorted(set().union(*[set(m) for m in series.values()]))
    D = [d for d in D if d >= '2026-01-01']

    def ret(d0, d1):
        out = {}
        for c, m in series.items():
            c0, c1 = m.get(d0), m.get(d1)
            if c0 and c1 and c0 > 0:
                out[c] = c1 / c0 - 1
        return out

    K = args.window
    rows = []
    for i in range(len(D) - 2 * K):
        a, b = ret(D[i], D[i + K]), ret(D[i + K], D[i + 2 * K])
        cs = [c for c in a if c in b]
        if len(cs) < args.min_names:
            continue
        corr = spearman([a[c] for c in cs], [b[c] for c in cs])
        if corr is None:
            continue
        s = sorted(cs, key=lambda c: a[c])
        q = max(1, len(s) // 10)
        mkt_b = statistics.mean(b[c] for c in cs)
        rows.append({'start': D[i], 'mid': D[i + K], 'end': D[i + 2 * K], 'n': len(cs),
                     'corr': round(corr, 4),
                     'a_mkt_pct': round(statistics.mean(a[c] for c in cs) * 100, 2),
                     'b_mkt_pct': round(mkt_b * 100, 2),
                     'd1_b_pct': round(statistics.mean(b[c] for c in s[:q]) * 100, 2),
                     'd1_excess_pp': round((statistics.mean(b[c] for c in s[:q]) - mkt_b) * 100, 2)})

    if not rows:
        print('no windows with enough overlap (exit 3)', file=sys.stderr)
        return 3

    corrs = [r['corr'] for r in rows]
    summary = {'n_windows': len(rows), 'mean': round(statistics.mean(corrs), 4),
               'median': round(statistics.median(corrs), 4),
               'min': round(min(corrs), 4), 'max': round(max(corrs), 4),
               'pct_le_-0.40': round(sum(1 for x in corrs if x <= -0.4) / len(corrs) * 100, 1)}
    print(f"\n{len(rows)} adjacent {K}-session windows")
    print(f"  autocorr mean {summary['mean']:+.3f}  median {summary['median']:+.3f}  "
          f"min {summary['min']:+.3f}  max {summary['max']:+.3f}")
    print(f"  <= -0.40 in {summary['pct_le_-0.40']}% of windows")

    groups = []
    for tag, keep in [('A-session drop <= -4%', lambda r: r['a_mkt_pct'] <= -4.0),
                      ('A-session -4%..+2%', lambda r: -4.0 < r['a_mkt_pct'] < 2.0),
                      ('A-session rise >= +2%', lambda r: r['a_mkt_pct'] >= 2.0)]:
        seg = [r for r in rows if keep(r)]
        if not seg:
            continue
        v = [r['corr'] for r in seg]
        groups.append({'tag': tag, 'n': len(seg), 'mean': round(statistics.mean(v), 4)})
        print(f"  {tag:<22} n={len(seg):>3}  mean autocorr {statistics.mean(v):+.3f}")

    ex = [r['d1_excess_pp'] for r in rows]
    print(f"\nbuy-the-worst-decile, unconditional: {statistics.mean(ex):+.2f} pp/window "
          f"(median {statistics.median(ex):+.2f}); best {max(ex):+.2f}, worst {min(ex):+.2f}")
    crash = [r for r in rows if r['a_mkt_pct'] <= -4.0]
    if crash:
        print(f"  only after a <=-4% A-session: {statistics.mean(r['d1_excess_pp'] for r in crash):+.2f} pp "
              f"over {len(crash)} overlapping windows ({sum(1 for r in crash if r['d1_excess_pp'] > 0)} positive)")

    if args.json:
        json.dump({'window': K, 'summary': summary, 'regime_groups': groups, 'windows': rows},
                  open(args.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', args.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
