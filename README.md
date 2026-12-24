# Does "volume confirmation" predict the next day in Chinese A-shares?

An honest replication attempt on **15,900 real stock-days** (584 liquid Shanghai/Shenzhen
names, June 2026 → early September 2026, bulk = June + July), using free public quote
endpoints — no API key, no paid data vendor.

Short answer: **the setup did not carry a stable edge. It flipped sign between two
consecutive months, and its size scaled with the market's own drift.** If you learn a
"rule" from one month of A-share data, you have learned that month, not the rule.

## Method

For every stock-day `t` with at least 5 prior bars and one forward bar:

| field | definition |
|---|---|
| `today` | `close[t] / close[t-1] - 1` |
| `vr` | `volume[t] / mean(volume[t-5 .. t-1])` — volume ratio vs 5-day average |
| `next` | `close[t+1] / close[t] - 1` — what we are trying to predict |

Then bucket by `today` and by `vr`, and report next-day mean / median / win-rate.
Finally, split every bucket by calendar month — that split is the whole point.

## Baseline

```
everything   n=15900   next-day mean=-0.063%   median=-0.123%   win=47.3%
```

The sample window drifts slightly down. Hold on to that number — it is the yardstick for
every "signal" below.

## Conditioned on today's move

```
down >3%          n= 2330   mean=-0.184%   win=45.8%
down 1-3%         n= 3530   mean=+0.110%   win=49.5%
flat +/-1%        n= 4743   mean=-0.061%   win=47.5%
up 1-3%           n= 3162   mean=-0.192%   win=46.0%
up 3-9.5%         n= 1797   mean=-0.260%   win=44.8%
limit-up >9.5%    n=  338   mean=+1.199%   win=56.5%
```

Only limit-ups show positive follow-through in aggregate — and even that, see the monthly
split below, is not a law.

## Conditioned on volume ratio

```
vol <0.7x   (dry)     n= 2293   mean=-0.121%   win=45.3%
vol 0.7-1.3x (normal) n=10852   mean=-0.050%   win=47.7%
vol 1.3-2x  (mild)    n= 2291   mean=-0.099%   win=46.7%
vol 2-3x    (spike)   n=  371   mean=+0.168%   win=50.4%
vol >3x     (huge)    n=   93   mean=-0.169%   win=48.4%
```

Volume alone is almost information-free here. "Huge volume" is not bullish.

## The cross: move × volume

```
up 3-9.5%   vol <0.7x     n=   37   mean=-0.295%   win=37.8%
up 3-9.5%   vol 0.7-1.3x  n=  828   mean=-0.560%   win=42.5%
up 3-9.5%   vol 1.3-2x    n=  709   mean=-0.049%   win=46.4%
up 3-9.5%   vol 2-3x      n=  187   mean=+0.346%   win=50.8%
up 3-9.5%   vol >3x       n=   36   mean=-0.617%   win=41.7%
```

This is the most-quoted version of the rule: *a big up day on weak volume fails, a big up
day on strong volume continues.* In aggregate the data agrees — the weak-volume bucket is
the second-worst in the entire study and it is **5.4% of all stock-days** (865 samples),
i.e. it is the thing retail traders most often buy.

But now split it by month.

## The regime test — same setup, two months

```
setup                    2026-06          2026-07          2026-08    stable?
limit-up >=9.5%        +2.18%/64.2%     -1.39%/35.6%     +5.46%/100%    flips
up 3-9.5%, vol >=2x    +0.48%/52.0%     -0.33%/44.2%     +2.32%/71.4%   flips
up 3-9.5%, vol 1.3-2x  +0.43%/52.6%     -0.71%/37.7%     +0.69%/52.6%   flips
up 3-9.5%, vol <1.3x   +0.18%/50.2%     -1.43%/32.5%     -0.61%/42.9%   flips
flat, vol <0.7x        -0.12%/44.8%     -0.17%/45.4%     +0.52%/52.8%   flips
down >3%, vol <0.7x    +0.01%/53.4%     -1.15%/33.9%     +0.57%/60.0%   flips
down >3%, vol >=2x     +0.60%/46.2%     -1.24%/36.8%         n/a        flips
```

**Every single setup flips.** The most dramatic: limit-up follow-through was +2.18% with a
64% win rate in June and −1.39% with a 36% win rate in July — same rule, same market, one
month apart. A trader who "validated" the rule in June and sized up in July would have paid
for the education in full.

## Excess over market drift

A setup's edge should be measured net of whatever the market itself did that month:

```
setup                   month      n    setup    drift    excess
limit-up >=9.5%        2026-06    229   +2.18%  +0.049%    +2.13pp
limit-up >=9.5%        2026-07    101   -1.39%  -0.236%    -1.15pp
up 3-9.5%, vol >=2x    2026-06    127   +0.48%  +0.049%    +0.43pp
up 3-9.5%, vol >=2x    2026-07     86   -0.33%  -0.236%    -0.09pp
up 3-9.5%, vol <1.3x   2026-06    462   +0.18%  +0.049%    +0.13pp
up 3-9.5%, vol <1.3x   2026-07    369   -1.43%  -0.236%    -1.20pp
down >3%, vol <0.7x    2026-06    103   +0.01%  +0.049%    -0.04pp
down >3%, vol <0.7x    2026-07    174   -1.15%  -0.236%    -0.91pp
```

The excess flips too — and it flips *harder* than the drift. These setups are not
independent alpha; they are **amplifiers of the current market regime**. When the tape's
next-day drift is positive, momentum setups magnify it; when it is negative, they magnify
the loss. Magnitude ratios in this sample: 1.4× to 6× the baseline drift.

## What actually holds up

1. **Measure net of drift, or don't measure at all.** A monthly equal-weighted next-day
   mean is one line of code and it removes the single largest source of fake "edge".
2. **Require the *excess* to keep its sign across at least two regimes** before risking
   money on it. In this sample that filter kills all seven setups — which is the correct
   output of an honest test, not a failure of the test.
3. **Sample size does not save you.** The buckets with the most samples (10,852 normal-volume
   days, 8,219 flat days) are the ones closest to the baseline. The buckets with the biggest
   headline numbers have the smallest n. n=93 "huge volume" days can produce any story you want.
4. **The most reliable line in the whole dataset is the baseline**: 47.3% win rate, negative
   mean. In a flat-to-down tape most aggressive entries have negative expectancy *before*
   costs and before A-share T+1 constraints, which this study does not model.

## Caveats (read these)

- 584 liquid, mostly well-known names — not the full ~5,200-stock market. Microcaps and
  newly listed names are not represented.
- Four months of data, heavily weighted to June–July. August/September buckets are shown
  but their n is tiny (5–36); do not read them as evidence.
- No transaction costs, no slippage, no T+1 executability check, no limit-up fill
  assumption. A signal that cannot be filled is not a signal.
- Volume ratio uses a 5-day average; different windows will produce different buckets.
- Overlapping windows: consecutive stock-days are not independent, so effective sample size
  is lower than the n shown. No significance testing is claimed anywhere.

## Run it

```bash
python study.py bars.json
```

`bars.json` needs `daily_history` (per-code list of `{date,open,high,low,close,volume}`) and
optionally `stocks` for names. Free sources that work without a key: Sina
`vip.stock.finance.sina.com.cn` market-center endpoints for snapshots, Tencent
`web.ifzq.gtimg.cn/appstock/app/fqkline/get` for daily K-lines.

---

## Follow-up (Sep 2026): a 3,145-stock breadth gauge — and two measurement bugs that flipped every conclusion

The study above used 584 names and four months. This follow-up scales it to **3,145
Shanghai/Shenzhen main-board stocks, 622 trading days (2024-01-26 → 2026-09-18), 904,775
pattern-labelled stock-days**, all from the free Tencent daily endpoint. Same rules, same
honesty requirement. It also found two ways the bigger sample can lie to you.

Artifacts: `breadth_gauge.py` (builds everything), `breadth_gauge.json` (the daily gauge),
`breadth_stats.json` (every number below).

### 1. The breadth gauge

Per day: share of the universe trading above its own 20-day moving average, share of stocks
up on the day, and the equal-weight return (the day's average stock move).

Latest print in the sample: **2026-09-18 — 32.63% above MA20, 28.3rd percentile of 622 days.**

Using it as a timing signal on the equal-weight universe (next 5 trading days):

```
breadth bucket   days   next-5d equal-weight   t      up-days
<20%               68            +0.80%      +2.22     63.2%
20-40%            163            -0.50%      -1.87     46.6%
40-60%            160            +0.93%      +3.51     60.6%
60-80%            143            +0.36%      +1.86     58.7%
>80%               83            +0.97%      +2.03     59.0%
```

Both tails are positive; the dead zone is 20-40%, which is where the market sat when this
was written. Year split (2024/2025/2026) keeps the sign of the 40-60% bucket in all three
years (+1.1 / +1.1 / +0.5) but the tails move around — treat the middle as the information.

### 2. Bug one — a ragged panel invents market days

Concatenating per-stock files gives 6,487 distinct dates, of which **5,870 are phantom
"days" where one or two stale files traded** (median 4 rows). Averaging over them changed
the answers:

```
pattern              clustered (622 real days)   over all dates incl. phantom
Uptrend              +0.191%  t=+1.47            +0.526%  t=+5.66
LowVolPullback       +0.317%  t=+2.29            +0.546%  t=+5.48
Sideways             +0.322%  t=+3.11            +0.020%  t=+0.28
```

Guard: require the day to have ≥500 stocks with a defined 20-day MA before it counts.

### 3. Bug two — date clustering inflates everything

Stock-days inside one session are not independent. "Oversold rebound" days above 60%
breadth showed a **row-level mean of +11.35%** at a 67.8% win rate. The same data, one
observation per day, is **+0.65%** (98 days). Two sessions carried it — 2026-07-31
(222 names, +14.25% average) and 2026-08-04 (34 names). Every statistic below is a mean of
per-day means; t uses the number of days.

### 4. What survives (mean of per-day means, forward 5 trading days)

```
pattern                days     rows      fwd5     t      row-level mean (naive)
OversoldRebound         462    5,934    +0.033%  +0.10    +1.547%   (47x inflation)
LowVolPullback          615  231,310    +0.317%  +2.29    +0.526%
Uptrend                 617  401,002    +0.191%  +1.47    +0.362%
Sideways                603  175,338    +0.322%  +3.11    +0.425%
Breakout+Volume         617   59,352    -0.432%  -2.84    -0.289%
HighLevelVolumeDrop     608    7,151    -1.557%  -6.30    -1.152%
```

Then subtract the same-day equal-weight universe return from every row — the beta test:

```
pattern                 excess fwd5     t
HighLevelVolumeDrop       -1.958%     -9.84
Breakout+Volume           -0.843%     -8.54
Uptrend                   -0.220%     -3.95
LowVolPullback            -0.117%     -2.18
OversoldRebound           -0.361%     -1.39
Sideways                  -0.065%     -0.94
```

**No bullish pattern beat the equal-weight universe.** Everything positive in the raw table
was market beta — including the "buy the uptrend" and "buy the pullback" rules. The only
statistically solid, regime-stable signals in this dataset are the two *avoidance* ones: a
high-level drop on heavy volume (−1.96%), and chasing a volume breakout (−0.84%).

### Caveats (still apply)

Main-board only (no ChiNext/STAR/BSE), 2024-2026 sample, no costs, no T+1 fill modelling,
overlapping 5-day windows (t-stats are optimistic, not conservative), and dozens of
signal × regime cells were inspected — at that count some t≈2 values are noise.

### Run it

```bash
python breadth_gauge.py path/to/history_ext   # one JSON per stock: [{date,open,high,low,close,volume}, ...]
```

---

# Sequel: gap-ups, and why "volume confirms" is backwards

`gap_study.py` — **1.91M main-board stock-days, 3,116 stocks, 641 adjusted daily bars
through 2026-10-22**. Same free-data spirit: no keys, no vendor, no strategy claims.

The question: when a stock opens with a gap, does the gap follow through — and does the
*volume* on that gap tell you anything?

```bash
python gap_study.py path/to/history_ext      # one JSON per stock, adjusted (qfq) bars
```

## Gap size alone

| gap bucket | n | next-day mean | next-day median | next-day win | fwd5 mean | fwd5 median | fwd5 win |
|---|---|---|---|---|---|---|---|
| +2~3% | 29,691 | +0.49% | +0.19% | 52.0% | +0.36% | -0.45% | 46.6% |
| +3~5% | 19,332 | +0.81% | +0.47% | 54.1% | +0.32% | -0.92% | 44.7% |
| +5~9% | 9,480 | +0.91% | +0.47% | 53.1% | +0.91% | -1.45% | 43.6% |
| **≥9% (limit-up gap)** | 9,310 | **-0.34%** | **-1.76%** | 45.4% | -0.90% | **-6.44%** | **32.8%** |
| baseline (all stock-days) | 1,905,994 | +0.07% | 0.00% | 48.0% | +0.36% | -0.13% | 48.2% |

Opening at the board limit is the *worst* bucket, not the best: two out of three lose over
five days, median -6.4%.

## Gap × volume ratio (volume / 20-day average)

Holding gap size fixed, a **below-average-volume gap** beats a **3x-volume gap** in every
bucket. Highest-priority cell:

| cell | n | next-day mean | next-day median | next-day win | fwd5 mean | fwd5 median | fwd5 win |
|---|---|---|---|---|---|---|---|
| +5~9% gap, vr<1 | 1,431 | +2.88% | +3.22% | 67.6% | +8.09% | +3.20% | 62.0% |
| +5~9% gap, vr 1-2 | 2,637 | +0.87% | +0.39% | 52.9% | +1.31% | -0.44% | 47.6% |
| +5~9% gap, vr 2-3 | 1,898 | +0.81% | +0.34% | 51.8% | -0.20% | -1.78% | 41.5% |
| +5~9% gap, vr>3 | 3,514 | +0.20% | -0.25% | 48.0% | **-1.71%** | **-3.32%** | **34.2%** |
| +3~5% gap, vr<1 | 3,812 | +1.07% | +0.80% | 59.4% | +2.39% | +0.91% | 54.9% |
| +3~5% gap, vr>3 | 4,575 | +0.90% | +0.75% | 54.8% | **-1.52%** | **-2.88%** | **34.3%** |

## Fat-tail audit (5-day forward)

| cell | n | mean | median | p25 | p75 | share of total P&L from best 5% |
|---|---|---|---|---|---|---|
| +5~9% gap, vr<1 | 1,424 | +8.09% | +3.20% | -4.79% | +15.22% | 54.2% |
| +5~9% gap, vr>3 | 3,497 | -1.71% | -3.32% | -8.42% | +2.53% | -104.1% |

The low-volume cell's mean is not a typical trade — the median (+3.2%) is. Over half the sum
comes from the best 5% of cases.

## Gap-downs

| gap | n | next-day mean | next-day median | next-day win |
|---|---|---|---|---|
| -3~-2% | 34,113 | +0.06% | 0.00% | 49.8% |
| -5~-3% | 21,717 | -0.20% | -0.27% | 46.6% |
| ≤-5% | 11,266 | **-1.82%** | **-1.94%** | **36.0%** |

Small gap-downs are indistinguishable from noise; large ones keep bleeding. No bounce edge.

## Latest session in the sample (2026-10-22)

57 of 3,116 stocks gapped ≥+2%: **70.2% closed below their open, 66.7% filled the gap the
same day.** Nine opened at/above +9.9%; seven of those held the limit, while 新亚制程 opened
+10.00% and closed -10.00% (-18.2% from open), and 九牧王 opened +9.38% and closed -6.35%.

## Caveats

Main-board only (no ChiNext/STAR/BSE), ST and delisting names dropped, adjusted (qfq) prices,
no transaction costs, no T+1 fill modelling, overlapping forward windows (so no t-stats are
quoted — the sample is large, not independent), and the window drifts positive
(baseline next-day +0.07%, fwd5 +0.36%). This is a measurement of what happened, not advice.

## Adjacent-window return autocorrelation (2026-12-03)

Does "the stocks that fell hardest over the last six sessions" predict "the stocks that
rise most over the next six"? Measured on every adjacent pair of 6-session windows in
2026-01-05..2026-12-03 (566 names with >=300 bars, 222 sessions, 210 windows):

| first window | windows | mean rank autocorrelation |
|---|---|---|
| drop <= -4% | 8 | **-0.263** |
| -4% .. +2% | 172 | -0.007 |
| rise >= +2% | 30 | -0.002 |
| all | 210 | **-0.016** (median -0.005, min -0.707, max +0.511) |

Only 8 of 210 windows (3.8%) read <= -0.40, and all of them are crash/rebound episodes.
The 11-13 -> 11-20 -> 12-03 episode read **-0.732** (n=563, permutation p<0.001): the
worst decile lost 21.10% then gained 15.63%, ending -8.77%; the best decile gained 7.27%
then lost 1.17%.

Buying the worst decile is worth **-0.32 pp per window** unconditionally across all 210
windows, and +3.93 pp only after a <= -4% first window -- eight overlapping windows, i.e.
roughly four independent episodes. Not a tradeable rule; a regime indicator at best.

`autocorr_regime.py` reproduces it. Two modes: `--codes universe_sample.txt` (bundled 59-name
sample, live fetch) or `--cache hist.json` (offline snapshot, shape
`{"history": {code: [{date, close}, ...]}}`) — the offline mode reproduces this study exactly
and is the one to use when the endpoint is throttling you. Other flags: `--window`, `--json`.
Run on the full 587-name snapshot it gives -0.017 for the mean across 210 windows, -0.31 pp/window
unconditionally, +4.20 pp after a <=-4% first window. Raw per-window output:
`results/autocorr-2026-12-03.json`. Note: bursting ~600 requests at the free Tencent
endpoint trips their WAF and it answers HTTP 501 for a while afterwards -- cache the
snapshot before analysing.

## Does the "fundamental" pillar read a financial statement? (2026-12-25)

`pillar_score_v2.py` ships three pillars: technical, intel, and one labelled
"fundamentals (ROE/PE/PB)". The third one never opens a statement. Its entire input is
the price tag (`<10 -> +2`, `<30 -> +1`) plus the 10-day coefficient of variation of the
close (`1%..4% -> +1`). Re-derived from those two inputs on 587 names: **587/587 exact
match**; 26.1% of the universe gets the maximum score.

Joined with a PE/PB snapshot (5,223 A-shares, 584 of the 587 matched):

| price tier | n | median PE | median PB | PE<=0 | below book | median mkt cap |
|---|---|---|---|---|---|---|
| < CNY 10 (+2) | 224 | 14.5 | 1.01 | 13.4% | 49.6% | CNY 24.8bn |
| 10-30 (+1) | 236 | 19.3 | 1.89 | 6.4% | 12.0% | CNY 26.9bn |
| >= 30 (+0) | 127 | 22.9 | 3.39 | 4.8% | 2.4% | CNY 38.6bn |

Rank correlation: score vs PB **-0.525**, vs PE -0.140. It is a book-value detector, and
13.4% of its top-scoring tier is loss-making. Three names in the current top 20 collect
"fundamental" points with negative earnings (PE -57.8, -23.9, -368).

Replace it with a PE/PB-only grade and re-rank: top-20 overlap **13/20** (the three
loss-makers leave; two profitable-but-expensive names leave too). But that repair is a
hypothesis, not an upgrade - one day of PE/PB cannot be backtested.

And the t-stats from the 11-12 audit: 70 evaluation dates at a 5-day horizon are about 14
independent observations (date t+1 shares 4 of its 5 forward days with date t). Dividing
by sqrt(5):

| pillar | mean IC (70 overlapping) | naive t | mean IC (14 non-overlapping) | independent t |
|---|---|---|---|---|
| technical | -0.0480 | -2.73 | -0.0546 | -1.10 |
| intel | -0.0552 | -3.31 | -0.0567 | -1.28 |
| "fundamental" (PIT) | +0.0674 | +2.48 | +0.0748 | +1.15 |
| composite | -0.0391 | -2.07 | -0.0436 | -0.79 |

Point estimates hold; every t-stat collapses. A fresh 15-month window shows the same
pattern for the mislabeled pillar: 305 overlapping windows +0.0411 (t=3.77) -> 61
independent windows +0.0376 (t=1.53); price tier alone 1.27, volatility point alone 1.46.

Reproduce: `overlap_fix_1225.py HIST.json`, `audit_fund_pillar_1225.py HIST.json SNAP.json`,
`fwd_ic_1225.py HIST.json`. Numbers:
`results/overlap_fix_2026-12-25.json`, `results/fund_pillar_audit_2026-12-25.json`,
`results/fwd_ic_2026-12-25.json`.
