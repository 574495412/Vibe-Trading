# Native session sequence learning (local extension)

`sequence_model_scores` extends the native statistical callback boundary without
changing `session_model_scores` or introducing an account simulator. Raw feature
inputs must come from the native factor registry/input owner. Output is a dated
stock-score panel for actual `factor_analysis`, then conditional supported
SignalEngine/backtest/actual bench workflows; model training is not a return.

Every example has one observed current session and one stock, with exactly the
specified number of contiguous XNYS session slots ending at that session. It
cannot borrow another stock's observations, pad absent prehistory, or read later
features. Context may precede a training/validation boundary: it is already known
history, not a target. UNKNOWN feature cells stay NaN at this interface. Only a
training-fitted model input processor may fill them; raw prices, eligibility,
target returns and missing trading rows are never replaced with zeros.

`matured_session_split` owns the existing 24 prior month/last six validation month
clock, at least twelve train months, whole-day cross-sectional partitions,
decision-time target maturity and training-target validation-boundary purge.
The current refit month is excluded. Model/fit failure raises; no baseline,
constant score or alphabetical selection fallback. Models refit on the explicit
schedule and issue fresh daily forecasts between refits.

The sequence callback receives training/validation lazy views and eligible
training-only point feature rows for normalizer fitting (labels not required
for those point rows). Views materialize only a requested batch, not an entire
expanded sequence tensor. Coordinates use native date-major/stock-axis order;
this is an explicit sampling-order difference from Qlib's instrument-major
TSDataSampler. Row and forecast digests, true context dates, train/validation
partitions and purged sessions are returned. An optional observation callback
can persist forecasts immediately; it does not alter the calculation.

Unlike Qlib DK_L with DropnaLabel and sampler `ffill+bfill`, native context keeps
all actual calendar slots, independent of whether the context row's future
target happens to be known. This avoids using an unknown future target to decide
whether a past feature row exists. No backward fill from later feature rows is
performed. This deliberate data-contract difference must be stated whenever a
source time-series model is adapted; it is not an exact Qlib dataset replay.
