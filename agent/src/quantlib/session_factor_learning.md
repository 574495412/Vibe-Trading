# Daily-observation native model clocks

`matured_session_split` and `session_model_scores` extend the native learning
interfaces to session observations. The original monthly helper keeps its
existing contract. Input arrays have explicit session, stock and ordered
feature axes; read-only float32 memmaps are supported, not filled or rewritten.

The frozen first use trains on the prior24 calendar months, excluding the
current refit month. The last6 prior months form validation; training must
cover at least12 months. Target endpoints must be known by the refit decision
and training targets cannot cross the first validation feature date. Whole
stock cross-sections share partitions. Missing targets or wholly unknown
features are excluded, rather than assigned artificial zeros.

A statistical callback returns a predictor at each explicit refit date.
That predictor supplies forecasts at subsequent observed completed closes
until the next refit. Future live inputs do not refit it. Insufficient history,
fit errors, nonfinite or degenerate predictions reject the research run; they
cannot turn into baseline scores or alphabetical stock selections. The owner
records train/validation arrays, target maturities and each live input hash.

These functions do not define a holding period, fee model, capital, execution
or NAV. The source Qlib next-close/following-close target is a one-session
forward return whose endpoints are at lags1 and2; it is not a two-session
holding return. Portfolio evidence still requires the supported SignalEngine
and actual native backtest/link/SQLite bench lifecycle. A daily strategy
requires a matched daily-cadence control, separate from the old monthly
baseline. Do not report source-horizon grouped returns as funded performance.
