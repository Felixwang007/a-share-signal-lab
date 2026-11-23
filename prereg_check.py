#!/usr/bin/env python3
"""
样本外检验 2026-11-23
11-12 那次审计（in-sample IC 全为负）保存了当日横截面。今天用真实后续行情检验：
把 11-12 收盘算出的综合分/技术分/20日反转，对 11-13..11-20 的实际收益做检验。
不允许改 11-12 的分数，也不允许挑日子。
"""
import json, math, statistics, sys, random

sys.path.insert(0, r'C:\Users\Administrator\stock_tools')
from three_pillar_v2 import tech_analysis, intel_score

H12 = r'C:\Users\Administrator\stock_tools\hist_1112.json'
H23 = r'C:\Users\Administrator\stock_tools\hist_1123.json'
LAST_SESSION = '2026-11-20'   # 丢掉今天的未收盘K线

def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0]*len(xs); i = 0
    while i < len(order):
        j = i
        while j+1 < len(order) and xs[order[j+1]] == xs[order[i]]:
            j += 1
        avg = (i+j)/2.0 + 1
        for k in range(i, j+1):
            r[order[k]] = avg
        i = j+1
    return r

def spearman(a, b):
    if len(a) < 5: return None
    ra, rb = ranks(a), ranks(b)
    n = len(a); ma = sum(ra)/n; mb = sum(rb)/n
    num = sum((ra[i]-ma)*(rb[i]-mb) for i in range(n))
    da = math.sqrt(sum((x-ma)**2 for x in ra)); db = math.sqrt(sum((x-mb)**2 for x in rb))
    if da == 0 or db == 0: return None
    return num/(da*db)

def slice_d(d, i, look=75):
    keys = ['date', 'open', 'high', 'low', 'close', 'volume']
    lo = max(0, i-look)
    return {k: d[k][lo:i+1] for k in keys}

def main():
    h12 = json.load(open(H12, encoding='utf-8'))['history']
    h23 = json.load(open(H23, encoding='utf-8'))['history']
    names = json.load(open(H12, encoding='utf-8')).get('names') or {}

    # 1) 11-12 快照的末根日期分布
    cnt = {}
    for v in h12.values():
        cnt[v[-1]['date']] = cnt.get(v[-1]['date'], 0) + 1
    print('11-12 快照末根分布:', sorted(cnt.items(), key=lambda x: -x[1])[:4])

    rows = []
    skipped = {}
    for code, bars in h12.items():
        if len(bars) < 90:
            skipped['short12'] = skipped.get('short12', 0) + 1
            continue
        fut = h23.get(code)
        if not fut:
            skipped['no_future'] = skipped.get('no_future', 0) + 1
            continue
        fut = [b for b in fut if b['date'] <= LAST_SESSION]
        if len(fut) < 30:
            skipped['short_fut'] = skipped.get('short_fut', 0) + 1
            continue
        # 重要：c0 必须在**同一份新快照**里取，避免两次拉取之间发生前复权重算导致假收益
        snap_date = bars[-1]['date']
        futmap = {b['date']: b['close'] for b in h23[code]}
        c0 = futmap.get(snap_date)
        if not c0:
            skipped['no_snap_bar'] = skipped.get('no_snap_bar', 0) + 1
            continue
        c1 = fut[-1]['close']
        if c0 <= 0:
            continue
        if abs(c0 / bars[-1]['close'] - 1) > 0.005:
            skipped['qfq_rebased'] = skipped.get('qfq_rebased', 0) + 1
        d = {k: [float(b[k]) for b in bars] for k in ['open', 'high', 'low', 'close', 'volume']}
        d['date'] = [b['date'] for b in bars]
        n = len(bars)
        dd = slice_d(d, n-1)
        t, _ = tech_analysis(dd)
        it, _ = intel_score(dd)
        closes = d['close']
        rev20 = (closes[-1]/closes[-21] - 1) if n >= 21 else 0.0     # 超跌 = 负
        mom5 = (closes[-1]/closes[-6] - 1) if n >= 6 else 0.0
        ret = c1/c0 - 1
        rows.append({'code': code, 'name': names.get(code) or code, 't': t, 'i': it,
                     'total': t+it, 'rev20': rev20, 'mom5': mom5, 'ret': ret,
                     'c0': c0, 'c1': c1, 'vol20': d['volume'][-1] / (statistics.mean(d['volume'][-21:-1]) or 1)})

    print('可用样本:', len(rows), '跳过:', skipped)
    if not rows: return
    # 交易日数
    dates = sorted({b['date'] for b in h23[list(h23)[0]] if '2026-11-12' < b['date'] <= LAST_SESSION})
    print('检验窗口交易日:', dates, f'({len(dates)} 天)')

    rets = [r['ret'] for r in rows]
    print(f"全样本 6日收益 均值 {statistics.mean(rets)*100:+.2f}%  中位 {statistics.median(rets)*100:+.2f}%  "
          f"胜率 {sum(1 for x in rets if x > 0)/len(rets)*100:.1f}%  std {statistics.stdev(rets)*100:.2f}%")

    for key, label in [('total', '综合分(t+i)'), ('t', '技术分'), ('i', '量价分'), ('rev20', '20日涨幅'), ('mom5', '5日涨幅')]:
        ic = spearman([r[key] for r in rows], rets)
        # 排列检验
        xs = [r[key] for r in rows]
        random.seed(42)
        cntge = 0; N = 2000
        for _ in range(N):
            perm = rets[:]
            random.shuffle(perm)
            v = spearman(xs, perm)
            if v is not None and abs(v) >= abs(ic): cntge += 1
        p = cntge/N
        print(f'  {label:<10} rank-IC = {ic:+.4f}  排列p={p:.3f}')

    def buckets(key, q=5, label=''):
        s = sorted(rows, key=lambda r: r[key])
        n = len(s); out = []
        for g in range(q):
            seg = s[g*n//q:(g+1)*n//q]
            out.append((g+1, min(x[key] for x in seg), max(x[key] for x in seg), len(seg),
                        statistics.mean(x['ret'] for x in seg)*100,
                        sum(1 for x in seg if x['ret'] > 0)/len(seg)*100))
        print(f'\n{label} 五分位 -> 未来6日收益:')
        for g, lo, hi, nn, m, wr in out:
            print(f'  Q{g}: 分[{lo:>7.2f},{hi:>7.2f}] n={nn:>3} 均值 {m:+.2f}%  胜率 {wr:.1f}%')
        return {'q': q, 'rows': [{'q': g, 'lo': round(lo, 3), 'hi': round(hi, 3), 'n': nn,
                                  'mean': round(m, 3), 'win': round(wr, 1)} for g, lo, hi, nn, m, wr in out],
                'spread_pp': round(out[-1][4]-out[0][4], 3)}

    res = {}
    res['total_q5'] = buckets('total', 5, '综合分')
    res['tech_q5'] = buckets('t', 5, '技术分')
    res['intel_q5'] = buckets('i', 5, '量价分')
    res['rev20_q5'] = buckets('rev20', 5, '20日涨幅(反转)')

    # top/bottom 50
    s = sorted(rows, key=lambda r: -r['total'])
    for tag, seg in [('综合分Top50', s[:50]), ('综合分Bottom50', s[-50:]),
                     ('量价分Top50', sorted(rows, key=lambda r: -r['i'])[:50]),
                     ('量价分Bottom50', sorted(rows, key=lambda r: r['i'])[-50:]),
                     ('20日涨幅最跌50', sorted(rows, key=lambda r: r['rev20'])[:50]),
                     ('20日涨幅最涨50', sorted(rows, key=lambda r: -r['rev20'])[:50]),
                     ('技术分Top50', sorted(rows, key=lambda r: -r['t'])[:50])]:
        m = statistics.mean(x['ret'] for x in seg)*100
        wr = sum(1 for x in seg if x['ret'] > 0)/len(seg)*100
        res[tag] = {'n': len(seg), 'mean': round(m, 3), 'win': round(wr, 1)}
        print(f'  {tag:<14} n={len(seg)} 均值 {m:+.2f}%  胜率 {wr:.1f}%')

    mkt = statistics.mean(rets)*100
    print(f'\n同期全样本均值 {mkt:+.2f}%')
    for tag in ['综合分Top50', '技术分Top50', '20日涨幅最跌50', '20日涨幅最涨50', '综合分Bottom50']:
        print(f'  超额 {tag}: {res[tag]["mean"]-mkt:+.2f} pp')

    out = {'generated': '2026-11-23', 'window': [dates[0], dates[-1]], 'sessions': len(dates),
           'n': len(rows), 'market_mean_pct': round(mkt, 3),
           'market_median_pct': round(statistics.median(rets)*100, 3),
           'market_win_pct': round(sum(1 for x in rets if x > 0)/len(rets)*100, 1),
           'buckets': res,
           'top10_by_total': [{'code': r['code'], 'name': r['name'], 'total': r['total'],
                               'ret6d_pct': round(r['ret']*100, 2)} for r in s[:10]],
           'bottom10_by_total': [{'code': r['code'], 'name': r['name'], 'total': r['total'],
                                  'ret6d_pct': round(r['ret']*100, 2)} for r in s[-10:]],
           }
    p = r'C:\Users\Administrator\stock_tools\oos_1123.json'
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('\nwrote', p)
    print('\n综合分 Top10 实际6日收益:')
    for x in out['top10_by_total']:
        print(f"  {x['code']} {x['name']:<6} 总分{x['total']:>+3d}  {x['ret6d_pct']:>+6.2f}%")
    print('综合分 Bottom10:')
    for x in out['bottom10_by_total']:
        print(f"  {x['code']} {x['name']:<6} 总分{x['total']:>+3d}  {x['ret6d_pct']:>+6.2f}%")

if __name__ == '__main__':
    main()
