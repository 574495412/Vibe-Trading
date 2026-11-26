# Two-month-lag monthly dollar volume

`lagged_monthly_dollar_volume` is a local input extension. The source definition
is `OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5`,
`Signals/pyCode/Predictors/DolVol.py`, with calendar-aware two-month lags from
`utils/stata_replication.py`. It is not an upstream validated trading strategy.

At a completed XNYS month end m, compute the total nominal share volume in m-2
times that month's last-session nominal closing price. The registered factor
uses minus its natural logarithm, following the pinned SignalDoc direction.
This is neither daily dollar-volume aggregation nor the preceding two observed
rows. Missing calendar months cannot shorten the lag.

Inputs have exactly aligned, unique, complete local XNYS session grids. Every
source-month price and volume must be finite and positive, and the source month
must contain no caller-declared known nonordinary event. Missing source history
remains unknown; zero volume and missing observations are not filled. The
explicit mask does not certify a complete event inventory. All stocks in a
cross-section require the same quote currency and consistent nominal share
units. A common constant volume rescaling shifts the factor by a constant and
preserves its cross-sectional ranks.

The module produces characteristics and coverage records, not account returns,
observed spreads, capacity or fees. The public current-vintage fixed-universe
study is an adaptation, not a CRSP/original-paper replication. Actual next-month
labels have variable session counts; `decay_horizon` metadata is not a claim
that those labels or the monthly rebalance have a fixed 21-session length.
