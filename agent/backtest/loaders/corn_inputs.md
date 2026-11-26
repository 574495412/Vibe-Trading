# Completed CORN price-relative history

`correlation_relative_history(price, events, symbols, as_of)` is a local input
adapter for the frozen `corn_pattern_allocation_native_20261117_v1` study.
It produces no portfolio weights, order, fill, cash balance or account NAV.
The caller loads hash-pinned price/event files with existing
`backtest.loaders.hrp_inputs.load_hrp_history`; this adapter reuses the shared
XNYS calendar validator and additionally requires exact price/event axes,
unique instrument columns and boolean event types.

`as_of` must be an actual, naive, midnight XNYS session in the admitted input.
Selected symbols must be distinct, present labels and are returned sorted.
Only observations at or before that completed decision are used. The selector
owns the monthly decision/next-open execution mapping; this helper does not
require a month end or consume an execution-day price.

Every original session from the supplied start through `as_of` remains in the
output. Adjacent finite positive closes give `price[t]/price[t-1]`; the first
row is NaN, never an invented relative1. A missing, nonfinite or nonpositive
price invalidates ratios using it as numerator or denominator. Unrepresentable
ratio overflow/underflow also remains NaN. There is no forward fill, synthetic
initial price, 252-session truncation, row deletion or calendar compression.

A known nonordinary flag masks only its own session's ratio, matching the
frozen source-unit adaptation. The next session can be valid if both actual
prices are positive and known; the helper does not propagate yesterday's flag
or infer an extra unit adjustment. Existing source price-unit admission owns
the economic compatibility of those prices. Unknown selected flags through
the decision are rejected; future flag values do not enter the ratio history.

The mature five-ratio query requires at least six actual close rows, and the
last five ratios for every selected stock must be finite and positive.
Otherwise the helper raises `UNKNOWN_CORN_CURRENT_PATTERN` or rejects short
history instead of invoking no-match uniform allocation. Old NaN cells remain
available to the CORN mathematics module, which separately admits only complete
five-session historical patterns and their actual successor. It must retain
their original positions, not join observations across unknown gaps.

The output is the existing price-only, pure-split research input. It is not a
total-return history, certification of historical first availability, or a new
corporate-action contract. Source ingestion, correlation threshold, optimizer,
cash mass and economic evidence remain owned by the separately frozen study
and the native SignalEngine/backtest/actual-bench lifecycle.
