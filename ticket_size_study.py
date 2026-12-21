#!/usr/bin/env python3
"""
ticket_size_study.py — what the 100-share board lot and the per-order fee schedule do
to a ranked A-share screen.

Measured on a 587-name main-board pool, snapshot 2026-12-18 close (Tencent forward-adjusted
daily bars pulled 2026-12-21 12:0x, intraday bar dropped).

Usage:
    python3 ticket_size_study.py HIST.json [--cache QUOTE_CACHE.json]
                                     [--last-session 2026-12-18] [--out result.json]

HIST.json format (what this repo stores):
    {"fetched_at": "...", "history": {"600726": [{"date","open","close","high","low","volume"}, ...]},
     "names": {"600726": "华电能源"}}

Fee model (deliberately explicit so you can re-run with your own):
    commission 0.025% per side, minimum CNY 5 per order
    stamp duty 0.05%, sell side only
    transfer fee 0.001%, both sides
    => friction(ticket) = 2*max(5, ticket*0.00025) + ticket*0.0005 + ticket*0.00002

Nothing here is an alpha claim. It is arithmetic about lot size, order size and clocks.
"""
import argparse, json, math, os, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pillar_score_v2 import tech_analysis, intel_score, fund_score

LOT = 100
MIN_COMM, RATE, STAMP, TRANSFER = 5.0, 0.00025, 0.0005, 0.00001


def fee_round_trip(ticket):
    return max(MIN_COMM, ticket * RATE) * 2 + ticket * STAMP + ticket * TRANSFER * 2


def slice_bars(bars, last_session, look=75):
    keep = [b for b in bars if b['date'] <= last_session]
    if not keep:
        return None, None
    k = keep[-look:]
    d = {key: [b[key] for b in k] for key in ('date', 'open', 'high', 'low', 'close', 'volume')}
    return d, keep[-1]['date']


def score_snapshot(hist, names, last_session):
    rows, skipped = [], {'short': 0, 'stale': 0}
    for code, bars in hist.items():
        d, last_date = slice_bars(bars, last_session)
        if not d or len(d['close']) < 25:
            skipped['short'] += 1
            continue
        if last_date != last_session:          # name suspended / frozen earlier
            skipped['stale'] += 1
            continue
        t, _ = tech_analysis(d)
        i, _ = intel_score(d)
        f, reasons = fund_score(code)
        price_term = 2 if any('低价' in r for r in reasons) else (1 if any('适中' in r for r in reasons) else 0)
        close = d['close'][-1]
        rows.append({'code': code, 'name': names.get(code) or '', 'close': close,
                     'lot': round(close * LOT, 2), 't': t, 'i': i, 'f': f, 'price_term': price_term,
                     'total': t + i + f})
    return rows, skipped


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0.0] * len(xs); i = 0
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
    ra, rb = ranks(a), ranks(b)
    n = len(a); ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((ra[i] - ma) * (rb[i] - mb) for i in range(n))
    da = math.sqrt(sum((x - ma) ** 2 for x in ra)); db = math.sqrt(sum((x - mb) ** 2 for x in rb))
    return num / (da * db) if da and db else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('hist')
    ap.add_argument('--cache', help='quote cache JSON (stocks/daily_history) used by the fund pillar')
    ap.add_argument('--last-session', default=None)
    ap.add_argument('--out')
    args = ap.parse_args()

    raw = json.load(open(args.hist, encoding='utf-8'))
    hist, names = raw['history'], raw.get('names') or {}
    last = args.last_session or max(b['date'] for v in hist.values() for b in v if b['date'] <=
                                    max(x['date'] for v in hist.values() for x in v))
    # by default: last session = the most common last-bar date that is NOT the fetch day
    if args.last_session is None:
        counts = {}
        for v in hist.values():
            if v:
                counts[v[-1]['date']] = counts.get(v[-1]['date'], 0) + 1
        days = sorted(counts.items(), key=lambda kv: -kv[1])
        last = days[0][0] if days[0][1] < 0.5 * len(hist) else days[1][0]
    res = {'source': os.path.basename(args.hist), 'fetched_at': raw.get('fetched_at'),
           'last_session': last, 'lot': LOT}
    res['has_intraday_bar'] = sum(1 for v in hist.values() if v and v[-1]['date'] > last)

    rows, skipped = score_snapshot(hist, names, last)
    res['skipped'], res['n_scored'] = skipped, len(rows)
    rows.sort(key=lambda r: (-r['total'], r['code']))

    # ---------- 1. ticket distribution ----------
    lots = sorted(r['lot'] for r in rows)
    q = lambda p: lots[min(len(lots) - 1, int(round(p / 100 * (len(lots) - 1))))]
    res['lot_cost'] = {'min': lots[0], 'p10': q(10), 'p25': q(25), 'median': q(50), 'p75': q(75),
                       'p90': q(90), 'max': lots[-1],
                       'le_1000': sum(1 for x in lots if x <= 1000), 'le_5000': sum(1 for x in lots if x <= 5000),
                       'le_10000': sum(1 for x in lots if x <= 10000), 'gt_10000': sum(1 for x in lots if x > 10000)}
    # ---------- 2. friction curve ----------
    res['friction_by_ticket'] = [
        {'ticket': t, 'fee': round(fee_round_trip(t), 2), 'fee_pct': round(fee_round_trip(t) / t * 100, 3),
         'keeps_of_10pct_move': round(10 - fee_round_trip(t) / t * 100, 3)}
        for t in (500, 1000, 2000, 3000, 5000, 10000, 20000, 50000, 100000)]
    floor = MIN_COMM * 2 / (0.005 - STAMP - TRANSFER * 2)
    res['floor_lot_for_0p5pct'] = round(floor, 1)
    res['floor_price_for_0p5pct'] = round(floor / LOT, 2)
    res['universe_above_floor'] = sum(1 for x in lots if x >= floor)

    # ---------- 3. where the top of the ranking lands ----------
    res['top20_rows'] = [{'code': r['code'], 'name': r['name'], 'close': r['close'], 'lot': r['lot'],
                     'total': r['total'], 't': r['t'], 'i': r['i'], 'f': r['f'], 'price_term': r['price_term'],
                     'fee_pct': round(fee_round_trip(r['lot']) / r['lot'] * 100, 2)}
                    for r in rows[:20]]
    for n in (10, 20, 50):
        sub = rows[:n]
        res[f'top{n}_stats'] = {'median_lot': statistics.median([r['lot'] for r in sub]),
                          'below_floor': sum(1 for r in sub if r['lot'] < floor),
                          'fee_ge_1pct': sum(1 for r in sub if fee_round_trip(r['lot']) / r['lot'] * 100 >= 1.0),
                          'above_10000': sum(1 for r in sub if r['lot'] > 10000)}

    # ---------- 4. the price term inside the score ----------
    tot = [r['total'] for r in rows]
    res['score'] = {'mean': round(statistics.mean(tot), 3), 'sd': round(statistics.stdev(tot), 3),
                    'price_term_dist': {str(v): sum(1 for r in rows if r['price_term'] == v) for v in (0, 1, 2)},
                    'mean_price_term': round(statistics.mean(r['price_term'] for r in rows), 3)}
    res['spearman'] = {'price_vs_total': round(spearman([r['close'] for r in rows], tot), 4),
                       'price_vs_techn': round(spearman([r['close'] for r in rows], [r['t'] for r in rows]), 4),
                       'price_vs_intel': round(spearman([r['close'] for r in rows], [r['i'] for r in rows]), 4),
                       'price_vs_fund': round(spearman([r['close'] for r in rows], [r['f'] for r in rows]), 4)}
    buckets = [(0, 5), (5, 10), (10, 20), (20, 50), (50, 100), (100, 1e9)]
    prof = []
    for lo, hi in buckets:
        sub = [r for r in rows if lo <= r['close'] < hi]
        if not sub:
            continue
        prof.append({'bucket': f'{lo:g}-{hi:g}' if hi < 1e8 else f'>{lo:g}', 'n': len(sub),
                     'universe_share': round(len(sub) / len(rows) * 100, 1),
                     'mean_total': round(statistics.mean(x['total'] for x in sub), 2),
                     'mean_t': round(statistics.mean(x['t'] for x in sub), 2),
                     'mean_i': round(statistics.mean(x['i'] for x in sub), 2),
                     'mean_f': round(statistics.mean(x['f'] for x in sub), 2),
                     'share_of_top50': round(sum(1 for x in rows[:50] if lo <= x['close'] < hi) / 50 * 100, 1)})
    res['price_profile'] = prof
    adj = sorted(rows, key=lambda r: (-(r['t'] + r['i'] + r['f'] - r['price_term']), r['code']))
    for n in (10, 20, 50):
        a = {r['code'] for r in rows[:n]}; b = {r['code'] for r in adj[:n]}
        res[f'overlap_without_price_term_top{n}'] = {'n': len(a & b), 'pct': round(len(a & b) / n * 100, 1)}
    res['top20_without_price_term'] = [{'code': r['code'], 'name': r['name'], 'close': r['close'],
                                        'lot': r['lot'], 'total': r['t'] + r['i'] + r['f'] - r['price_term']}
                                       for r in adj[:20]]
    res['median_lot_original_top20'] = statistics.median([r['lot'] for r in rows[:20]])
    res['median_lot_priceblind_top20'] = statistics.median([r['lot'] for r in adj[:20]])

    # ---------- 5. how old is the quote the price term reads ----------
    if args.cache and os.path.exists(args.cache):
        cache = json.load(open(args.cache, encoding='utf-8'))
        cst = cache.get('stocks', {})
        diffs, crossed10, crossed30, missing = [], 0, 0, 0
        for r in rows:
            px = float((cst.get(r['code']) or {}).get('price', 0) or 0)
            if px <= 0:
                missing += 1; continue
            diffs.append(abs(px / r['close'] - 1))
            if (px < 10) != (r['close'] < 10): crossed10 += 1
            if (px < 30) != (r['close'] < 30): crossed30 += 1
        res['quote_cache'] = {'file_updated_field': cache.get('updated'), 'n_compared': len(diffs), 'n_missing': missing,
                              'median_abs_diff_pct': round(statistics.median(diffs) * 100, 1),
                              'p90_abs_diff_pct': round(sorted(diffs)[int(0.9 * len(diffs))] * 100, 1),
                              'max_abs_diff_pct': round(max(diffs) * 100, 1),
                              'gt_20pct': sum(1 for x in diffs if x > 0.2),
                              'crossed_10_bracket': crossed10, 'crossed_30_bracket': crossed30}

    # ---------- 6. what the intraday bar would have done ----------
    if res['has_intraday_bar']:
        rows_intra = {}
        for code, bars in hist.items():
            if len(bars) < 25:
                continue
            k = bars[-75:]
            d = {key: [b[key] for b in k] for key in ('date', 'open', 'high', 'low', 'close', 'volume')}
            t, _ = tech_analysis(d); i, _ = intel_score(d); f, _ = fund_score(code)
            rows_intra[code] = t + i + f
        common = [c for c in rows_intra if any(r['code'] == c for r in rows)]
        fin = {r['code']: r['total'] for r in rows}
        changed = sum(1 for c in common if fin[c] != rows_intra[c])
        o_f = sorted(common, key=lambda c: (-fin[c], c))[:20]
        o_i = sorted(common, key=lambda c: (-rows_intra[c], c))[:20]
        res['intraday_effect'] = {'n': len(common), 'scores_changed': changed,
                                  'scores_changed_pct': round(changed / len(common) * 100, 1),
                                  'top20_overlap': len(set(o_f) & set(o_i))}

    print(json.dumps({k: v for k, v in res.items() if k not in ('top20_rows', 'top20_without_price_term', 'price_profile')},
                     ensure_ascii=False, indent=1)[:4000])
    print('\nprice_profile:')
    for p in prof:
        print('  ', p)
    print('\ntop20:')
    for r in res['top20_rows']:
        print('  ', r)
    if args.out:
        json.dump(res, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('\nwrote', args.out)


if __name__ == '__main__':
    main()
