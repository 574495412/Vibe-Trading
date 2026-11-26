# Monthly AR2 spread measurement

`monthly_ar2_spread(ohlc, volume, decisions, event_mask=...)` independently
implements AR2 from the pinned MIT `eguidotti/bidask` source at commit
`1caba55d63ebab6c855536be51c43bdfc48d2dec`, declared R version2.1.5.
The separately frozen `ar2_spread_source_native_20261117_v1` protocol owns
source bytes, the 2017 paper, local factor direction and economic admission.
This module does not import or execute reference R code or an account engine.

Let `eta[u]=(log(H[u])+log(L[u]))/2`. The raw two-session statistic is
`q[u]=4*(log(C[u-1])-eta[u-1])*(log(C[u-1])-eta[u])`.
`daily_squared_spread` returns this signed q, which can legitimately be
negative; `daily_spread` returns `sqrt(max(q,0))`. A known nonpositive q gives
a valid zero daily estimate, while an unknown pair remains NaN. The monthly
`spread` is the mean of these daily square roots by their right endpoint u.
There is no Corwin–Schultz additive overnight range adjustment, exponential
or tanh conversion, clipping after a monthly mean, or carried bad-day price.

The right endpoint controls availability and month attribution: q on a
month's first session uses the preceding month's final close and both
sessions' midpoint inputs, but belongs to the new month. It cannot be
reported at the earlier center session before the next high/low is known.
The first supplied session has unknown q because no prior close is invented.

Inputs are exactly aligned nonempty H/L/C and volume DataFrames on a unique,
ordered, naive midnight daily grid containing every actual XNYS session
between the endpoints. Volume and all three prices must be finite and
strictly positive, H>L, and C must lie between L−H*1e−10 and H+H*1e−10.
Both current and preceding bars must pass. A bad bar masks its own pair and
the following pair; it does not make another stock unknown. No high/low
ratio cap is imported from the separate Corwin–Schultz implementation.

Decisions must be observed actual last XNYS sessions of their calendar
months. A partially supplied month stays unknown, even if enough rows are
present. At least12 complete valid two-session pairs ending inside the full
month are required, a stricter local condition than the paper's12 applicable
days. The known Boolean event mask covers the same axes; any nonordinary
flag inside the month or its preceding supplied actual session invalidates
that stock's entire monthly estimate. The event guard does not rewrite the
raw daily measurement. With no supplied preceding session, the first pair
is simply unknown and is excluded from the valid-pair count.

`coverage` is a list of per-decision records: decision, accepted and reason;
completed months additionally report event_crossing, min_pairs, max_pairs,
negative_daily_squared_estimates and zero_daily_estimates. These counts are
input diagnostics, not returns or independent observations.

Caller-owned nominal units, historical security identity and event coverage
remain explicit public-data limitations. The estimate is neither an observed
bid/ask quote nor a replacement for native fees, slippage or capacity. Source
spread measurement does not establish the local low-friction return sign.
Factor evidence still requires Registry/factor_analysis and, conditionally,
the supported native strategy/backtest/actual-bench lifecycle.
