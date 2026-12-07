"""Follow-up: decompose the two surviving rules.
1) gap-up: is the edge in the gap itself or in the 'unfilled' filter? size buckets?
2) limit-up chase: distribution/median/percentiles, is edge in tail?
3) 三连阴 baseline comparison already done; add 'entry 1 day later' delay test (does the
   signal work if you wait one more day) to see if it's edge or just noise.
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
    ma20=[None]*n
    for i in range(19,n): ma20[i]=sum(close[i-19:i+1])/20
    stocks.append(dict(code=code,close=close,open=op,hi=hi,lo=lo,vol=vol,ma20=ma20,n=n,
                       dates=[b['date'] for b in bars]))

base5=[]
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t]>0 and s['vol'][t]>0: base5.append(s['close'][t+5]/s['close'][t]-1)
B5=st.mean(base5)

def stats(xs, label):
    if len(xs)<20: return
    xs_s=sorted(xs)
    q=lambda p: xs_s[int(p*(len(xs_s)-1))]
    m=st.mean(xs)
    print(f'{label:44s} n={len(xs):6d} mean={m*100:+6.2f}% ex={((m-B5)*100):+6.2f}% '
          f'med={st.median(xs)*100:+6.2f}% p5={q(.05)*100:+6.1f}% p25={q(.25)*100:+6.2f}% '
          f'p75={q(.75)*100:+6.2f}% win={sum(1 for x in xs if x>0)/len(xs)*100:5.1f}%')
    return dict(n=len(xs),mean=m,ex=m-B5,med=st.median(xs),p5=q(.05),p25=q(.25),p75=q(.75),
                win=sum(1 for x in xs if x>0)/len(xs))

print(f'baseline fwd5 = {B5*100:+.3f}%  (n={len(base5)})')
print('\n--- gap-up decomposition (fwd5, entry at close of signal day) ---')
out={}
buckets={'gap 1-2%':[], 'gap 2-4%':[], 'gap >4%':[]}
unfilled={k:[] for k in buckets}; filled={k:[] for k in buckets}
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t]<=0 or s['vol'][t]<=0: continue
        g=s['open'][t]/s['close'][t-1]-1
        if g<=0.01: continue
        r=s['close'][t+5]/s['close'][t]-1
        k='gap 1-2%' if g<0.02 else ('gap 2-4%' if g<0.04 else 'gap >4%')
        buckets[k].append(r)
        (unfilled if s['lo'][t]>s['close'][t-1] else filled)[k].append(r)
for k in buckets:
    stats(buckets[k], f'ALL {k}')
    stats(unfilled[k], f'  unfilled(low>prev close) {k}')
    stats(filled[k], f'  filled  {k}')
    out[k]=dict(all=stats(buckets[k],' '), u=stats(unfilled[k],' '), f=stats(filled[k],' '))

print('\n--- limit-up chase (fwd1 and fwd5 distributions) ---')
lu1=[];lu5=[]
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t-1]<=0 or s['vol'][t]<=0: continue
        if s['close'][t]/s['close'][t-1]-1>=0.098:
            lu1.append(s['close'][t+1]/s['close'][t]-1)
            lu5.append(s['close'][t+5]/s['close'][t]-1)
base1=[]
for s in stocks:
    for t in range(20,s['n']-5):
        if s['close'][t]>0 and s['vol'][t]>0: base1.append(s['close'][t+1]/s['close'][t]-1)
B1=st.mean(base1)
print(f'baseline fwd1 = {B1*100:+.3f}%')
stats(lu1,'limit-up -> fwd1'); stats(base1,'baseline fwd1')
stats(lu5,'limit-up -> fwd5')
x=sorted(lu5)
print(f'  limit-up fwd5: worst 1% = {x[max(0,int(.01*len(x)))]*100:.1f}%, '
      f'p5={x[int(.05*len(x))]*100:.1f}%, mean of top decile={st.mean(x[int(.9*len(x)):])*100:+.1f}%')
print(f'  if you drop the top 5% of winners, mean = {st.mean(x[:int(.95*len(x))])*100:+.2f}%  (vs baseline {B5*100:+.2f}%)')
print(f'  share of total sum from top 5% names = '
      f'{sum(x[int(.95*len(x)):])/sum(x)*100:.0f}%' if sum(x)>0 else ' n/a')

print('\n--- delay test: enter one day later (t+1 close -> t+6 close) ---')
def delay(fn,label):
    a=[];b=[]
    for s in stocks:
        for t in range(20,s['n']-6):
            if s['close'][t]<=0 or s['vol'][t]<=0: continue
            if fn(s,t):
                a.append(s['close'][t+5]/s['close'][t]-1)
                b.append(s['close'][t+6]/s['close'][t+1]-1)
    if len(a)<20: return
    print(f'{label:36s} n={len(a):6d} same-day={st.mean(a)*100:+6.2f}% delayed1={st.mean(b)*100:+6.2f}%')

def r_3down(s,t):
    c=s['close']; return all(c[t-k]<c[t-k-1] for k in range(3))
def r_gap(s,t):
    return s['open'][t]>s['close'][t-1]*1.01 and s['lo'][t]>s['close'][t-1]
def r_lu(s,t):
    return s['close'][t-1]>0 and s['close'][t]/s['close'][t-1]-1>=0.098
delay(r_gap,'gap up unfilled'); delay(r_3down,'3 down days'); delay(r_lu,'limit-up')
