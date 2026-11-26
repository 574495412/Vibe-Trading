# Local daily precomputed-score SignalEngine adapter

`PanelRankingSignalEngine` is a local extension of existing native `generate`
and `select_rebalance_targets_at` interfaces, not upstream functionality or a
second backtest engine. It emits signal strengths and explicit target weights.
Native GlobalEquityEngine still owns orders, actual holdings, fees, settlement,
corporate actions and NAV. Only the real hypothesis/config/scaffold/SignalEngine/
backtest/link/actual SQLite bench chain can establish research account returns.

Each score row is an actual XNYS close decision. The panel has a complete native
daily calendar and unique named stocks; execution is exactly the next XNYS
session. `carry_monthly_budgets` carries the most recent explicitly admitted
source budget by its original first execution date; no prehistory or future
monthly budget is filled. Source observation <= score decision < execution is
checked. Budgets are finite [0,1], with caller-owned tighter limits if required.

Generation reindexes each stock to native rows with a finite positive close before ranking;
an unobserved stock cannot alter its peers' ranks. It never forward/backfills
raw forecasts. Unknown/nondecision observations emit no positive signal, using
the same transport convention as the existing native ranking strategy. The
timed selector requires enough known lagged ranks and raises on unsupported
coverage rather than constructing a successful cash-only period. It protects
the best-ranked funded incumbents, replaces at most n_drop and equal-weights
top_k within the supplied budget. This retains the original holdings selector's
normal-data rule. The engine applies its own one-bar signal shift; the adapter
does not shift again or implement fills.

`read_score_panel` verifies a SHA256-pinned local CSV with round-trip precision.
It does not fetch URLs or refresh prices. A native generated wrapper may load
that panel and a frozen schedule in `SignalEngine.__init__`, then inherit this
class. Precomputed future rows are permitted only as transport for separately
verified causal scores; generation operates per date without full-period fits.
Tests compare true future/prefix inputs and native next-open/actual-holdings
behavior. The adapter cannot certify how model features, availability, labels,
parameters or macro inputs were created. Native Registry/FA, duplication and
study-specific economic admission gates remain the producer's responsibility.
