"""Single consistent pass for the 2026-12-07 Dev.to article.
Everything (rule table, gap buckets, limit-up distributions, delay test) comes from
this one loop so no two numbers in the article can disagree about warm-up/range.
"""
import json, math, statistics as st

D = json.load(open('C:/Users/Administrator/stock_tools/hist_1203.json', encoding='utf-8'))
H = D['history']
stocks = []
for code, bars in H.items():
    if len(bars) < 80: continue
    n = len(bars)
    close=[b['close'] for b in bars]; op=[b['open'] for b in bars]
    hi=[b['high'] for b in bars]; lo=[b['low'] for b in bars]; vol=[b['volume'] for b in bars]
    ma20=[None]*n; vma20=[None]*n
    for i in range(n):
        if i>=19:
            ma20[i]=sum(close[i-19:i+1])/20
            vma20[i]=sum(vol[i-19:i+1])/20
    stocks.append(dict(code=code,close=close,open=op,hi=hi,lo=lo,vol=vol,ma20=ma20,vma20=vma20,
                       n=n,dates=[b['date'] for b in bars]))

base1=[];base5=[]
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t]<=0 or s['vol'][t]<=0: continue
        base1.append(s['close'][t+1]/s['close'][t]-1)
        base5.append(s['close'][t+5]/s['close'][t]-1)
B1=st.mean(base1);B5=st.mean(base5)
print(f'BASELINE n1={len(base1)} n5={len(base5)} f1={B1*100:+.4f}% f5={B5*100:+.4f}% '
      f'win1={sum(x>0 for x in base1)/len(base1)*100:.2f}% win5={sum(x>0 for x in base5)/len(base5)*100:.2f}%')

def sig(fn):
    out=[]
    for s in stocks:
        for t in range(20,s['n']-5):
            if s['close'][t]<=0 or s['vol'][t]<=0: continue
            if fn(s,t):
                out.append((s['dates'][t], s['close'][t+1]/s['close'][t]-1,
                            s['close'][t+5]/s['close'][t]-1,
                            s['close'][t+6]/s['close'][t+1]-1 if t+6 < s['n'] else None))
    return out

def r3(s,t):
    c=s['close']; return all(c[t-k]<c[t-k-1] for k in range(3))
def r5(s,t):
    c=s['close']; return all(c[t-k]>c[t-k-1] for k in range(5))
def lu(s,t):
    return s['close'][t-1]>0 and s['close'][t]/s['close'][t-1]-1>=0.098
def ma(s,t):
    c,m=s['close'],s['ma20']
    if m[t] is None or m[t-1] is None: return False
    if not (c[t]>m[t] and c[t-1]<=m[t-1]): return False
    if any(m[t-k] is None for k in range(1,5)): return False
    return all(c[t-k]<=m[t-k] for k in range(1,5))
def vb(s,t):
    return s['close'][t]>max(s['hi'][t-20:t]) and s['vol'][t]>1.5*s['vma20'][t]
def dry(s,t):
    v,vm=s['vol'],s['vma20']
    if vm[t] is None or vm[t-5] is None: return False
    return v[t-5]<0.6*vm[t-5] and v[t]>1.5*vm[t] and s['close'][t]>s['close'][t-1]
def gap(s,t):
    return s['open'][t]>s['close'][t-1]*1.01 and s['lo'][t]>s['close'][t-1]

RULES=[('3 consecutive down days',r3),('5 consecutive up days',r5),('limit-up day, buy next close',lu),
       ('first close above MA20 in 5d',ma),('volume breakout above 20d high',vb),
       ('volume dry-up then 1.5x pop',dry),('gap up >1%, never filled',gap)]
def tstat(xs):
    sd=st.stdev(xs); return st.mean(xs)/(sd/math.sqrt(len(xs))) if sd>0 else 0

print('\n%-34s %6s %8s %8s %6s %6s %8s %8s %8s' % ('rule','n','fwd5','excess','win5','t','h1exc','h2exc','delay1'))
res=[]
for name,fn in RULES:
    S=sig(fn)
    f5=[x[2] for x in S]; f1=[x[1] for x in S]; d1=[x[3] for x in S if x[3] is not None]
    ds=sorted(x[0] for x in S); cut=ds[len(ds)//2]
    h1=[x[2] for x in S if x[0]<cut]; h2=[x[2] for x in S if x[0]>=cut]
    r=dict(name=name,n=len(S),fwd1=st.mean(f1),fwd5=st.mean(f5),ex5=st.mean(f5)-B5,
           win5=sum(x>0 for x in f5)/len(f5),t=tstat(f5),
           h1=st.mean(h1),h2=st.mean(h2),delay=st.mean(d1),cut=cut,
           med5=st.median(f5))
    res.append(r)
    print('%-34s %6d %+7.2f%% %+7.2f%% %5.1f%% %+6.2f %+7.2f%% %+7.2f%% %+7.2f%%' % (
        name,r['n'],r['fwd5']*100,r['ex5']*100,r['win5']*100,r['t'],
        (r['h1']-B5)*100,(r['h2']-B5)*100,r['delay']*100))

print('\n--- gap buckets (fwd5), one pass ---')
bk={}
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t]<=0 or s['vol'][t]<=0 or s['close'][t-1]<=0: continue
        g=s['open'][t]/s['close'][t-1]-1
        if g<=0.01: continue
        k='1-2%' if g<0.02 else ('2-4%' if g<0.04 else '>4%')
        rec=s['close'][t+5]/s['close'][t]-1
        u = s['lo'][t]>s['close'][t-1]
        bk.setdefault(k,{'all':[],'u':[],'f':[]})
        bk[k]['all'].append(rec); bk[k]['u' if u else 'f'].append(rec)
for k in ['1-2%','2-4%','>4%']:
    d=bk[k]
    print(f"gap {k:5s} all n={len(d['all']):5d} mean={st.mean(d['all'])*100:+.2f}% ex={(st.mean(d['all'])-B5)*100:+.2f}% | "
          f"unfilled n={len(d['u']):5d} mean={st.mean(d['u'])*100:+.2f}% ex={(st.mean(d['u'])-B5)*100:+.2f}% | "
          f"filled n={len(d['f']):5d} mean={st.mean(d['f'])*100:+.2f}% ex={(st.mean(d['f'])-B5)*100:+.2f}%")

print('\n--- limit-up distributions ---')
S=sig(lu); f1=[x[1] for x in S]; f5=[x[2] for x in S]
xs=sorted(f5)
q=lambda a,p: a[int(p*(len(a)-1))]
print(f'fwd1 n={len(f1)} mean={st.mean(f1)*100:+.2f}% win={sum(x>0 for x in f1)/len(f1)*100:.1f}% med={st.median(f1)*100:+.2f}%')
print(f'fwd5 n={len(f5)} mean={st.mean(f5)*100:+.2f}% med={st.median(f5)*100:+.2f}% p5={q(xs,.05)*100:+.1f}% p95={q(xs,.95)*100:+.1f}%')
top=sum(xs[int(.95*len(xs)):]); tot=sum(xs)
print(f'drop top5% mean={(st.mean(xs[:int(.95*len(xs))]))*100:+.2f}% | top5% share of sum={top/tot*100:.0f}%')

json.dump(dict(baseline=dict(n=len(base5),fwd1=B1,fwd5=B5), results=res,
               gap_buckets={k:{kk:(len(vv),st.mean(vv)) for kk,vv in v.items()} for k,v in bk.items()}),
          open('C:/Users/Administrator/stock_tools/ta_rules_1207.json','w',encoding='utf-8'),
          ensure_ascii=False,indent=1)
print('\nsaved')
