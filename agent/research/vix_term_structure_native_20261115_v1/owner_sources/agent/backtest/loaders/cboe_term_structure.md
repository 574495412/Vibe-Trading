# Cboe spot/three-month term state at native equity opens

`vix_term_structure_at_open` is a local native input extension. The inputs are
the Cboe VIX and VIX3M implied-volatility indices; the research execution account
continues to hold stocks and cash. The mathematical reference uses the ratio
VIX3M/VIX strictly greater than1.0. Equality is OFF, while missing values remain
UNKNOWN in a nullable Boolean column.

Each source binds bytes, SHA256, index identity and the corresponding official
Cboe daily-file URL. The existing `cboe_vix_session_inputs` owns schema, OHLC,
complete-session selection and the modeled17:15 America/New_York clock. The
existing `vix_inputs_at_open` owns exact previous-XNYS-session selection and
availability against actual exchange opens, including DST. Current-session
index bars are unused; yesterday's missing/invalid observation cannot fall
back to an older one. Provider rows on equity holidays stay source evidence.

Both legs require the same immediately preceding session. A duplicate source
hash is rejected. The current historical files and modeled clock do not certify
first-seen history, original versions or real feed delivery. The initial study
requires complete paired inputs before dispatching any portfolio accounts.

This common market state creates no cross-sectional factor IC. It supplies
only an input to supported SignalEngine allocation. Source leverage, synthetic
close-to-close PnL, interest and simplified cost assumptions do not enter the
stock-basket adaptation. Native cash/whole-share funding, fees, settlement and
actual fills remain owned by the project backtest engine.
