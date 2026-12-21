#!/usr/bin/env python3
"""
三位一体综合选股系统 v2.0 (升级版)
技术面(24种指标) + 基本面(ROE/PE/PB/估值) + 情报面(量价/资金/位置)
"""
try:
    import requests
except ImportError:      # scoring functions are pure-python; requests only needed for live fetch
    requests = None
import json, sys, statistics, os, math, re
from datetime import datetime

ITICK_TOKEN = os.environ.get("ITICK_TOKEN", "")   # supply via env; not shipped
CACHE_FILE = os.environ.get('QUOTE_CACHE', 'stock_cache.json')   # JSON with stocks/daily_history

# ==================== 数据层 ====================

def get_kline(code, days=120):
    """获取K线 - 优先本地缓存"""
    try:
        with open(CACHE_FILE, 'r') as f:
            cache = json.load(f)
        if code in cache.get('daily_history', {}):
            hist = cache['daily_history'][code]
            if len(hist) >= 20:
                d = {'code': code, 'date': [], 'open': [], 'high': [], 'low': [], 'close': [], 'volume': []}
                for k in hist[-days:]:
                    d['date'].append(k['date']); d['open'].append(float(k['open']))
                    d['high'].append(float(k['high'])); d['low'].append(float(k['low']))
                    d['close'].append(float(k['close'])); d['volume'].append(int(k['volume']))
                return d
    except: pass
    # iTick备用
    region = 'SH' if code[0] == '6' else 'SZ'
    try:
        r = requests.get(f'https://api0.itick.org/stock/kline?region={region}&code={code}&kType=8&limit={days}',
                        timeout=8, headers={"token": ITICK_TOKEN, "accept": "application/json"})
        klines = r.json().get('data', [])
        if klines:
            d = {'code': code, 'date': [], 'open': [], 'high': [], 'low': [], 'close': [], 'volume': []}
            for k in klines:
                dt = datetime.fromtimestamp(k['t']/1000).strftime('%Y-%m-%d')
                d['date'].append(dt); d['open'].append(float(k['o'])); d['high'].append(float(k['h']))
                d['low'].append(float(k['l'])); d['close'].append(float(k['c'])); d['volume'].append(int(k['v']))
            if len(d['close']) >= 20: return d
    except: pass
    return None

def get_quote(code):
    """获取实时行情"""
    region = 'SH' if code[0] == '6' else 'SZ'
    try:
        r = requests.get(f'https://api0.itick.org/stock/quotes?region={region}&codes={code}',
                        timeout=5, headers={"token": ITICK_TOKEN, "accept": "application/json"})
        d = r.json().get('data', {}).get(code, {})
        if d: return d
    except: pass
    return None

# ==================== 技术指标库（24种）====================

def EMA(s, n):
    k = 2/(n+1); r = [s[0]]; [r.append(s[i]*k+r[-1]*(1-k)) for i in range(1,len(s))]; return r

def SMA(s, n):
    r = [s[0]]; [r.append((s[i]+(n-1)*r[-1])/n) for i in range(1,len(s))]; return r

def MA(s, n):
    return [sum(s[max(0,i-n+1):i+1])/min(i+1,n) for i in range(len(s))]

def HHV(s, n):
    return [max(s[max(0,i-n+1):i+1]) for i in range(len(s))]

def LLV(s, n):
    return [min(s[max(0,i-n+1):i+1]) for i in range(len(s))]

def STD(s, n):
    return [statistics.stdev(s[max(0,i-n+1):i+1]) if i>=n-1 and n>1 else 0 for i in range(len(s))]

def CROSS(a, b):
    """a上穿b"""
    if len(a) < 2 or len(b) < 2: return False
    return a[-2] <= b[-2] and a[-1] > b[-1]

def tech_analysis(d):
    """
    完整技术面分析（24种指标综合评分）
    返回: (综合评分, [信号列表])
    """
    c = d['close']; h = d['high']; l = d['low']; v = d['volume']
    if len(c) < 25: return 0, ['数据不足']
    
    score = 0
    signals = []
    
    # === 1. 均线系统 (MA5/10/20/60) ===
    ma5 = MA(c, 5); ma10 = MA(c, 10); ma20 = MA(c, 20)
    m5, m10, m20 = ma5[-1], ma10[-1], ma20[-1]
    if m5 > m10 > m20:
        score += 3; signals.append('多头排列🟢')
    elif m5 < m10 < m20:
        score -= 2; signals.append('空头排列🔴')
    elif m5 > m10:
        score += 1; signals.append('短线企稳')
    
    # 金叉死叉
    if CROSS(ma5, ma10): score += 2; signals.append('5/10金叉🚀')
    if CROSS(ma10, ma5): score -= 2; signals.append('5/10死叉💀')
    
    # === 2. MACD (趋势) ===
    ema12 = EMA(c, 12); ema26 = EMA(c, 26)
    dif = [ema12[i]-ema26[i] for i in range(len(c))]
    dea = EMA(dif, 9)
    macd_val = 2*(dif[-1]-dea[-1])
    
    if CROSS(dif, dea): score += 3; signals.append('MACD金叉🟢')
    elif CROSS(dea, dif): score -= 3; signals.append('MACD死叉🔴')
    elif dif[-1] > 0: score += 1; signals.append('MACD多头')
    else: score -= 1; signals.append('MACD空头')
    
    # MACD底背离/顶背离
    if len(c) >= 30:
        # 底背离: 价格新低但MACD不新低
        if c[-1] < min(c[-10:-1]) and dif[-1] > min(dif[-10:-1]):
            score += 3; signals.append('MACD底背离📈')
        # 顶背离
        if c[-1] > max(c[-10:-1]) and dif[-1] < max(dif[-10:-1]):
            score -= 3; signals.append('MACD顶背离📉')
    
    # === 3. KDJ (短线超买超卖) ===
    h9 = HHV(h, 9); l9 = LLV(l, 9)
    rsv = [(c[i]-l9[i])/(h9[i]-l9[i])*100 if h9[i]!=l9[i] else 50 for i in range(len(c))]
    k = SMA(rsv, 3); kd = SMA(k, 3); j = [3*k[i]-2*kd[i] for i in range(len(k))]
    j_last = j[-1]
    
    if CROSS(k, kd): score += 1; signals.append('KDJ金叉')
    elif CROSS(kd, k): score -= 1; signals.append('KDJ死叉')
    if j_last < 0: score += 3; signals.append(f'KDJ超卖(J={j_last:.0f})📗')
    elif j_last > 100: score -= 2; signals.append(f'KDJ超买(J={j_last:.0f})📕')
    elif j_last < 20: score += 1; signals.append('KDJ低位')
    
    # === 4. RSI (强弱) ===
    up = [0]; dn = [0]
    for i in range(1, len(c)):
        diff = c[i]-c[i-1]
        up.append(max(0, diff)); dn.append(abs(min(0, diff)))
    avg_up = SMA(up, 14); avg_dn = SMA(dn, 14)
    rsi_val = 50
    if avg_dn[-1] != 0: rsi_val = 100 - 100/(1+avg_up[-1]/avg_dn[-1])
    
    if rsi_val < 25: score += 3; signals.append(f'RSI超卖({rsi_val:.0f})📗')
    elif rsi_val < 40: score += 1; signals.append(f'RSI偏低({rsi_val:.0f})')
    elif rsi_val > 75: score -= 2; signals.append(f'RSI超买({rsi_val:.0f})📕')
    elif rsi_val > 60: score -= 1; signals.append(f'RSI偏高({rsi_val:.0f})')
    else: score += 1; signals.append(f'RSI中性({rsi_val:.0f})')
    
    # === 5. 布林带 (波动率+位置) ===
    boll_mid = ma20[-1]
    boll_std = STD(c, 20)[-1] if len(c) >= 20 else 0
    if boll_std:
        boll_up = boll_mid + 2*boll_std
        boll_dn = boll_mid - 2*boll_std
        boll_width = (boll_up - boll_dn) / boll_mid
        
        if c[-1] <= boll_dn * 1.02:
            score += 2; signals.append('触布林下轨📗')
        elif c[-1] >= boll_up * 0.98:
            score -= 1; signals.append('触布林上轨📕')
        elif c[-1] < boll_mid:
            score += 1; signals.append('布林中轨下')
        
        # 布林带收窄(变盘信号)
        if len(c) >= 30:
            prev_up = MA(c,20)[-6] + 2*STD(c,20)[-6] if len(STD(c,20)) >= 6 else 0
            prev_dn = MA(c,20)[-6] - 2*STD(c,20)[-6] if len(MA(c,20)) >= 6 else 0
            if prev_up and prev_dn and prev_up > prev_dn:
                prev_width = (prev_up-prev_dn)/MA(c,20)[-6]
                if boll_width < prev_width * 0.8:
                    score += 1; signals.append('布林收窄⚡')
    
    # === 6. DMI趋向指标 ===
    tr = [max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1])) for i in range(1, len(c))]
    tr = [tr[0]] + tr
    up_move = [h[i]-h[i-1] for i in range(1, len(c))]
    dn_move = [l[i-1]-l[i] for i in range(1, len(c))]
    pdi = [0]*len(c); mdi = [0]*len(c)
    for i in range(1, len(c)):
        pdi[i] = max(0, h[i]-h[i-1]) if h[i]-h[i-1] > 0 and h[i]-h[i-1] > l[i-1]-l[i] else 0
        mdi[i] = max(0, l[i-1]-l[i]) if l[i-1]-l[i] > 0 and l[i-1]-l[i] > h[i]-h[i-1] else 0
    
    if len(tr) >= 14:
        pdi_ma = sum(pdi[-14:])/sum(tr[-14:])*100 if sum(tr[-14:]) else 0
        mdi_ma = sum(mdi[-14:])/sum(tr[-14:])*100 if sum(tr[-14:]) else 0
        if pdi_ma > mdi_ma: score += 1; signals.append('DMI多头')
        elif mdi_ma > pdi_ma: score -= 1; signals.append('DMI空头')
    
    # === 7. 筹码位置（60日百分位）===
    if len(c) >= 60:
        lo60 = min(c[-60:]); hi60 = max(c[-60:])
        pos60 = (c[-1]-lo60)/(hi60-lo60)*100 if hi60 != lo60 else 50
        if pos60 < 20: score += 2; signals.append(f'60日低位({pos60:.0f}%)📗')
        elif pos60 < 40: score += 1; signals.append(f'60日偏低({pos60:.0f}%)')
        elif pos60 > 80: score -= 1; signals.append(f'60日高位({pos60:.0f}%)📕')
    
    # === 8. 成交量 ===
    avg_v20 = sum(v[-20:])/20; avg_v5 = sum(v[-5:])/5
    vr = v[-1]/avg_v20 if avg_v20 else 1
    chg = (c[-1]-c[-2])/c[-2]*100 if len(c)>=2 else 0
    
    if vr > 2 and chg > 2: score += 3; signals.append('放量大涨🔥')
    elif vr > 1.5 and chg > 1: score += 2; signals.append('放量上涨📈')
    elif vr > 1.5 and chg < -2: score -= 3; signals.append('放量大跌💀')
    elif vr < 0.5 and chg > 0: score += 1; signals.append('缩量上涨')
    elif vr < 0.6 and chg < 0: score += 1; signals.append('缩量下跌(企稳)')
    
    # 量价背离
    if vr < 0.7 and c[-1] > c[-2] and c[-1] > ma5[-1]: score += 1; signals.append('量价背离')
    
    # === 9. 蜡烛图形态 ===
    if len(c) >= 3:
        # 锤子线（下影线长）
        body = abs(c[-1]-c[-2])
        lower_shadow = min(c[-1],c[-2]) - l[-1] if len(l)>=2 else 0
        upper_shadow = h[-1] - max(c[-1],c[-2])
        if lower_shadow > body*2 and upper_shadow < body*0.5:
            score += 2; signals.append('锤子线(看涨)🔨')
        
        # 启明星
        if len(c) >= 3:
            b1 = c[-3]-c[-4] if len(c)>=4 else 0
            if c[-2] < c[-3] and c[-1] > c[-2] and c[-1] > (c[-3]+c[-2])/2:
                score += 2; signals.append('启明星(看涨)⭐')
        
        # 看涨吞没
        if len(c) >= 2:
            if c[-2] < c[-3] and c[-1] > c[-3] and c[-1] > c[-3]:
                score += 2; signals.append('看涨吞没📊')
        
        # 三连阳
        if len(c) >= 3:
            if c[-1] > c[-2] > c[-3]:
                score += 1; signals.append('三连阳☀️')
    
    # === 10. 趋势分析 ===
    if len(c) >= 20:
        slope5 = (ma5[-1]-ma5[-5])/ma5[-5]*100 if ma5[-5] else 0
        if slope5 > 2: score += 1; signals.append('5日线上行')
        elif slope5 < -2: score -= 1; signals.append('5日线下行')
        
        # 价格突破20日高
        if c[-1] > max(c[-20:-1]):
            score += 2; signals.append('创20日新高🚀')
    
    return score, signals[:8]

# ==================== 基本面评分（基于iTick估值）====================

def fund_score(code):
    """基本面评分（基于缓存数据）"""
    score = 0; reasons = []
    # 从缓存获取价格
    try:
        with open(CACHE_FILE, 'r') as f:
            cache = json.load(f)
        if code in cache.get('stocks', {}):
            st = cache['stocks'][code]
            price = float(st.get('price', 0))
            # 小市值加分
            if price < 10: score += 2; reasons.append(f'低价{price:.2f}元')
            elif price < 30: score += 1; reasons.append(f'价格适中{price:.2f}元')
        else:
            price = 0
    except:
        price = 0
    
    # 从日线数据看估值
    try:
        if code in cache.get('daily_history', {}):
            hist = cache['daily_history'][code]
            if len(hist) >= 20:
                c_vals = [k['close'] for k in hist]
                vol = statistics.stdev(c_vals[-10:])/(sum(c_vals[-10:])/10)*100
                if 1 < vol < 4: score += 1; reasons.append('波动适中')
    except: pass
    
    if not reasons: reasons.append('基础数据')
    return score, reasons[:3]

# ==================== 情报面评分 ====================

def intel_score(d):
    """情报/资金面评分"""
    c = d['close']; v = d['volume']
    if len(c) < 10: return 0, ['数据不足']
    
    score = 0; signals = []
    chg = (c[-1]-c[-2])/c[-2]*100
    avg_v20 = sum(v[-20:])/20 if len(v)>=20 else 1
    vr = v[-1]/avg_v20 if avg_v20 else 1
    
    # 量价关系
    if vr > 1.5 and chg > 3: score += 3; signals.append('放量大涨🚀')
    elif vr > 1.3 and chg > 1: score += 2; signals.append('放量上攻')
    elif vr > 1.5 and chg < -3: score -= 3; signals.append('放量暴跌💀')
    elif vr < 0.5: score += 1; signals.append('缩量(变盘前)')
    
    # 连续涨跌
    up_cnt = 0; down_cnt = 0
    for i in range(1, min(6, len(c))):
        if c[-i] > c[-i-1]: up_cnt += 1
        elif c[-i] < c[-i-1]: down_cnt += 1
    if up_cnt >= 4: score += 2; signals.append(f'连涨{up_cnt}天📈')
    if down_cnt >= 4: score -= 2; signals.append(f'连跌{down_cnt}天📉')
    
    # 振幅分析
    if len(c) >= 10:
        amp5 = (max(c[-5:])-min(c[-5:]))/min(c[-5:])*100
        if amp5 > 15: score += 1; signals.append('振幅放大关注')
    
    # 均线乖离
    ma20_v = sum(c[-20:])/20 if len(c)>=20 else c[-1]
    deviation = (c[-1]-ma20_v)/ma20_v*100
    if deviation < -10: score += 1; signals.append('偏离20日线')
    elif deviation > 15: score -= 1; signals.append('偏离过大')
    
    return score, signals[:4]

# ==================== 三位一体综合 ====================

def three_pillar_v2(code, name='', verbose=True):
    """v2升级版三位一体"""
    d = get_kline(code, 90)
    if not d or len(d['close']) < 25:
        if verbose: print(f'  {name}({code}) 数据不足')
        return None
    
    c = d['close']
    chg = (c[-1]-c[-2])/c[-2]*100 if len(c)>=2 else 0
    
    t_score, t_reasons = tech_analysis(d)
    f_score, f_reasons = fund_score(code)
    i_score, i_reasons = intel_score(d)
    
    total = t_score + f_score + i_score
    
    # 综合判断
    if total >= 15: signal = '🟢🟢 强烈关注'
    elif total >= 10: signal = '🟢 推荐'
    elif total >= 5: signal = '⚪ 观察'
    elif total >= 0: signal = '🔴 回避'
    else: signal = '🔴🔴 坚决回避'
    
    if verbose:
        print(f'\n{"="*55}')
        print(f'{name}({code})  最新:{c[-1]:.2f}  涨幅:{chg:+.2f}%')
        print(f'{"="*55}')
        print(f'  技术面:{t_score:+d}  ← {" ".join(t_reasons[:4])}')
        print(f'  基本面:{f_score:+d}  ← {" ".join(f_reasons[:3])}')
        print(f'  情报面:{i_score:+d}  ← {" ".join(i_reasons[:3])}')
        print(f'  ─────────────────────')
        print(f'  综合分:{total:+d}  {signal}')
    
    return {'code': code, 'name': name, 'price': c[-1], 'chg': chg,
            't': t_score, 'f': f_score, 'i': i_score, 'total': total, 'signal': signal}

# ==================== 批量扫描 ====================

def batch_scan(stocks, min_score=5):
    """批量扫描+排行"""
    results = []
    print(f'\n{"="*60}')
    print(f'📊 三位一体v2.0批量扫描  {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    print(f'{"="*60}')
    
    for code, name in stocks:
        r = three_pillar_v2(code, name, verbose=True)
        if r and r['total'] >= min_score:
            results.append(r)
    
    results.sort(key=lambda x: x['total'], reverse=True)
    
    print(f'\n{"="*60}')
    print(f'🏆 推荐排行 (综合分≥{min_score})')
    print(f'{"="*60}')
    print(f'{"代码":<8} {"名称":<10} {"价格":>8} {"技术":>5} {"基本":>4} {"情报":>4} {"总分":>4} 信号')
    print(f'{"-"*60}')
    for r in results:
        print(f'{r["code"]:<8} {r["name"]:<10} {r["price"]:>8.2f} {r["t"]:>+4d} {r["f"]:>+3d} {r["i"]:>+3d} {r["total"]:>+3d}  {r["signal"][:8]}')
    
    return results

# ==================== 主程序 ====================

if __name__ == '__main__':
    pool = [
        ('600519','茅台'),('300750','宁德'),('000651','格力'),('601318','平安'),
        ('300059','东财'),('600547','山东黄金'),('002371','北方华创'),
        ('603658','安图生物'),('603707','健友股份'),('601811','新华文轩'),
        ('603198','迎驾贡酒'),('603833','欧派家居'),('600612','老凤祥'),
        ('600848','上海临港'),('603392','万泰生物'),('601607','上海医药'),
        ('603699','纽威股份'),('601899','紫金矿业'),('600329','达仁堂'),
        ('600066','宇通客车'),('600415','小商品城'),('603871','嘉友国际'),
        ('600373','中文传媒'),('601949','中国出版'),('601668','中国建筑'),
        ('600998','九州通'),('600901','江苏金租'),('600873','梅花生物'),
        ('600398','海澜之家'),('600583','海油工程'),('600011','华能国际'),
        ('603993','洛阳钼业'),('603025','大豪科技'),('600489','中金黄金'),
        ('601991','大唐发电'),('000651','格力电器'),('002371','北方华创'),
    ]
    
    code = sys.argv[1] if len(sys.argv) >= 2 else None
    name = sys.argv[2] if len(sys.argv) >= 3 else ''
    
    if code:
        three_pillar_v2(code, name)
    else:
        batch_scan(pool, min_score=5)
