# Causal HK dividend features

`backtest.dividend_features` is a local research extension of Vibe-Trading
0.1.18. It reuses `engines.timed_dividends.TimedDividends`; it does not replace
the native account engine or produce executable portfolio returns.

`causal_cash_reinvestment_index` starts fractional mathematical stock units at
the first observed close, without inheriting earlier ex-date entitlements.
Existing units earn dividends before new purchases on each session. Unpaid
claims are marked by the native owner using only notices and FX available
strictly before that session. Cash is reinvested at the actual session open only
when the native owner releases it. On an ex-date without a session, entitlement
is processed at the next observed session before reinvestment. The first
observation is an acquisition at its close, so it cannot earn an ex-date claim
already processed earlier that day.

This is a stock-plus-earned-claim feature with a stated cash reinvestment
convention. It is not a conventional index that reinvests a future final HKD
amount on its ex-date. Fractional units, no fees, and gross dividend assumptions
are appropriate to a characteristic; board lots, investor tax scenarios, fees,
capacity, settlement and available cash must still be tested by the native
SignalEngine/backtest workflow. The returned journal records feature units,
earned claims, unpaid marks and released cash used for reinvestment.

All non-dividend actions, including splits, raise by default. Explicit
`unsupported_policy="segment"` is available for diagnostic feature research:
the first observed action session is missing; the next usable close starts a
new segment at the base value. Previous segment units and claims are discarded
solely to delimit research history. This policy does not resolve, sell or cancel
any real account holding or claim. `history_window_mask(result, lookback)` must
exclude every rolling window spanning that boundary. Recursive indicators also
need their own missing-data restart contract. Native accounts continue to fail
if they hold an unsupported action.

`dividend_holding_labels` values one stock unit acquired at the observation
close and held to a future session close. It adds only dividends whose ex-date
falls strictly after acquisition and no later than the endpoint. Dividend cash
is not reinvested inside this label. Entitlements earned before acquisition are
never inherited. Each label uses the knowledge available at its endpoint;
unknown future endpoints and unsupported-action windows remain missing. These
are forward predictive labels for `factor_analysis`, not net strategy returns.

Inputs require complete, finite, positive open/close observations on unique,
sorted, naive daily dates; explicit symbol-specific dividend contracts; and
explicitly sourced other actions. The caller must independently verify the
venue session calendar and raw price provenance. Missing or stale FX fails;
future final conversion is never used as a fallback. Dividend payment and final
FX clocks, tax inputs and their validation belong to `TimedDividends`.

For cross-sectional factors, mask unsupported histories and restore any
cross-sectional normalization after masking. A missing characteristic must not
silently become zero alpha. Registry computation and native factor analysis
remain mandatory; source coverage, prefix invariance and unit tests do not
establish predictive power, historical account profit or independent validity.

Validation is in `agent/tests/test_dividend_features.py`. The v23 research
folder contains frozen contracts, actual-data prefix checks, registry/factor
analysis receipts and the separate native account workflow artifacts.
