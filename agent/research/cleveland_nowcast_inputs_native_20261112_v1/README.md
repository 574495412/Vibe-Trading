# Cleveland Fed model-point nowcasts: native input completion

The native `backtest.loaders.cleveland_nowcast` extension parses immutable
Cleveland Fed monthly chart archives and admits exact initial-release minus
pre-publication **model-point** errors. These are not market survey consensus
surprises. The existing empty historical-consensus result remains unchanged.

Two official archives cover 161 target months, July 2013 through November 2026,
for month-over-month and year-over-year CPI, core CPI, PCE and core PCE.
Independent raw-tooltip/date reconciliation checks 53,432 forecast states,
including blank states. This is not 53,432 independent economic events.
Four separate display-actual curves and all release annotations are excluded
from forecasting inputs. Month/year rollover and source tooltip positions are
validated, with explicit rejection of schema and chronology conflicts.

Publication is modeled at 10:00 New York on the forecast date. Availability is
conservatively the end of that local date plus one hour. Thus a same-day
post-CPI model update cannot enter the 08:30 CPI release's prediction error.
The current chart-generation comment is never an observation publication clock.
These assumptions do not certify historical first-seen availability or prove
that the publisher never corrected an old forecast point.

Cached BLS initial CPI/core CPI releases supply 112 actual readings over 56
reference months. Every actual matches an exact series, target month, unit,
transformation and seasonal-adjustment model point available before release,
with a maximum forecast age of seven days. Latest missing/invalid points stay
unknown; no older-value rescue or revision replacement is allowed. Independent
scalar pairing confirms all 112 errors. A real 2024-12-31 prefix remains exact
after future forecast mutation and deletion.

BLS's cached published YoY readings have one decimal, while Cleveland's
display-actual values retain more precision. All 112 Cleveland actuals round
to the same BLS published value; their unrounded values differ by at most
0.0498203 percentage points. The native actual contract remains the BLS
published reading. Display actuals are used only for this cross-source check,
never as forecasts or replacement actuals. The initial exact-precision
diagnostic is preserved alongside the precision reconciliation.

The initial full parse correctly rejected 112 pairs because a new parser used
`yoy` while the project's BLS contract uses `YoY`. That output, source version
and test failures are retained. The fix emits the project's canonical `YoY`
and `MoM` from the exact source axis. No values, signs, thresholds or weights
changed. Test-fixture corrections (future clock collisions, exact-duplicate handling
and a stale alias) are also retained; the final relevant suite has **47 passing tests**.

This input checkpoint creates no factor, factor-analysis result, account return
or bench. The separate frozen strategy experiment is under
[us_nowcast_error_native_20261112_v1](../us_nowcast_error_native_20261112_v1/README.md).
It uses common macro states rather than inventing a cross-sectional IC for
one economy-wide number. The broad 50% net calendar CAGR / 25% drawdown target
remains incomplete.

Sources: [official dataset and timing/SA definitions](https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting),
[2023 model assessment](https://www.clevelandfed.org/publications/economic-commentary/2023/ec-202306-real-time-assessment-inflation-nowcasting-cleveland-fed).
The paper describes forecasting accuracy, not the local equity trading rules.
Raw source receipts and hashes are in `runtime/reference`; detailed checks are
in [results.json](results.json), [published_precision_reconciliation.json](published_precision_reconciliation.json)
and [schema_correction.json](schema_correction.json). No new market,
dividend or corporate-action data was requested.
