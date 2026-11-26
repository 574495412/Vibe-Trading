# Local AnnouncementReturn source-kernel inputs

This is a local native extension for `core_announcement_return_sum`.
The source is [OpenSourceAP/CrossSection, fixed commit9f053398](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ZZ2_AnnouncementReturn.py).
The full Python/Stata sources, SignalDoc and GPL2 license were read through
the native document reader, without executing/importing external code.
This does not replicate the original Chan/Jegadeesh/Lakonishok1996 paper.

The executed Python and Stata kernels agree: sum four daily stock returns
minus four `(Mkt-RF + RF)` observations over event offsets[-2,+1]. Five
stock closes[-3,+1] are required. The Python ABOUTME says three days, and
SignalDoc describes[-1,+2] and a different RF sign. Those conflicts are
preserved; this implementation explicitly follows the executed kernel.
The source's limit6 monthly carry is implemented causally, without using a
future last-event month to decide whether today's tail remains eligible.

`announcement_return_inputs` accepts dated raw SEC metadata per exact
single-class issuer identity. Only original8-K with literal Item2.02 enters.
Acceptance timestamps retain the supplied timezone and receive a declared
one-hour buffer. The NewYork acceptance date anchors the window; nontrading
dates map to the next actual XNYS session. These are local adaptations of
CompustatRDQ, not certified first earnings-release dates or quarterly identities.
`reportDate` is retained for diagnostics and never substituted for publication.

Only a completed window at an actual XNYS month-end close is eligible. Choose
the latest `(window_end,known_at,accession)` within0..6 calendar-month lags.
An uncompleted new window has not replaced the previous completed signal;
after completion, missing/invalid newest inputs remain unknown, without
falling back to older valid prices. All five prices must be positive/finite,
all four market returns finite and greater than−1. A cached pure/nonordinary
unit event anywhere across the five-close interval invalidates that window.
No missing prices, series dates, returns, or events are filled as observed zero.

The supporting study prepares existing nominal candidate closes and uses
unchanged native `monthly_volatility_inputs.read_french_daily` for the exact
202609CRSP-vintage archive. Stock returns exclude cash dividends; the published
French market reference retains its own return definition. These are not
CRSPstock-level total-return replication or certified historical data vintages.
Using market-reference returns does not add cash dividends to funded accounts.

The Registry owns subtraction of the two admitted arithmetic sums, the
native factor_analysis owns predictive and grouped-return evaluation, and
supported SignalEngine/hypothesis/config/backtest/bench modules would own
any funded combination. A grouped diagnostic curve is not an account NAV.
Prediction labels, metadata horizon21 and actual account holding/rebalancing
rules remain distinct. This highly correlated filing-response variant is
not a new independent news source or a consensus earnings-surprise factor.

Research contract and actual evidence:
`agent/research/announcement_return_source_native_20261117_v1/`.
