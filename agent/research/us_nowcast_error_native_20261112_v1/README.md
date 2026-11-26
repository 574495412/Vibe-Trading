# Frozen model-point macro-state rules: native rejection

The Cleveland Fed supplies daily inflation model-point forecasts, distinct
from market survey consensus. This local strategy experiment uses the latest
initial CPI and core CPI releases minus their exact pre-release model points.
The equal mean of two percentage-point errors defines a common macro state.
The source's forecasting assessment does not publish these equity rules.

The hypothesis and parameters were frozen before new error-state derivation
and account results. Of 42 original month-end decisions, 19 have a positive
paired mean error and 23 a nonpositive error. Latest incomplete/invalid data
would fall back to the original adaptive budget, without older-period rescue;
this executed window has zero unknown decisions. Reference age is capped at
75 days and each pre-release forecast at seven days.

- **Cap**: positive model error caps the original adaptive budget at 0.5;
  otherwise preserve the original adaptive budget.
- **Switch**: positive model error uses budget 0.5; nonpositive error uses 1.0.
- **Full control**: budget 1.0 throughout, isolating exposure from macro timing.

All stock score fields, eligibility, Top10/drop1 selection, monthly execution
sessions, quotes, fees and cash-account rules are unchanged. The common macro
input is not a stock cross-sectional factor, so Registry/factor_analysis counts
are zero. The supported SignalEngine, hypothesis/config/scaffold, native
backtest subprocesses, links and actual SQLite initial benches complete.

Matched account: 2023-04-03 through 2026-09-30, USD10,000, fixed 2022 US495
cohort, no leverage, native integer shares and settlement. All cash dividends
are excluded. Stress doubles the original commissions/minimums and slippage.

| Frozen policy | Standard net calendar CAGR | Drawdown | Stress CAGR | Drawdown |
|---|---:|---:|---:|---:|
| Original adaptive baseline | 34.40% | 19.98% | 32.88% | 20.33% |
| Model-error cap | 26.90% | 15.15% | 24.32% | 15.55% |
| Model-error switch | 30.96% | 19.61% | 29.03% | 19.65% |
| Full-budget exposure control | 38.69% | 22.81% | 37.62% | 23.06% |

All eight accounts complete with eight real initial benches. Both original
control paths match exactly in equity, positions and targets. All eight
isolated strategy clones are disabled. Both new macro policies underperform
the adaptive baseline and the full-budget control, and neither reaches
50% calendar CAGR with drawdown at most25%. Preserve these failures; do not
rescue them by changing the sign, zero threshold, pairing, weights or window.
The full-budget result is a repeated exposure control, not a new macro alpha.

The native target/cash/NAV audits inspect actual execution calendars and actual
held positions. Independent scalar checks match all42 macro states and real
prefixes survive future error mutation/deletion. Native loaded score fields
are checked against the unchanged input CSVs. No external account simulator
supplies primary returns.

Input evidence and47 passing tests are in
[cleveland_nowcast_inputs_native_20261112_v1](../cleveland_nowcast_inputs_native_20261112_v1/README.md).
The parser's initial lowercase `yoy`/BLS `YoY` mismatch is preserved in rejected
input output; canonical naming was fixed before any account. Values and trading
rules were unchanged. The source has historical daily points, but acquisition
of a current archive and modeled publication/processing clocks do not certify
historical first-seen or absence of publisher corrections. BLS actuals retain
their published one-decimal precision. This observed history is not independent
out-of-sample validation.

Evidence: [protocol.json](protocol.json), [screen_summary.json](screen_summary.json),
[results.json](results.json), [native_field_audit.json](native_field_audit.json).
The 50%/25% goal remains incomplete. No new SEC, market, dividend or
corporate-action data was requested. No orders, deployments or service changes.
