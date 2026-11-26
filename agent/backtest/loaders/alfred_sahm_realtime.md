# Local ALFRED real-time Sahm vintage admission

This local extension consumes published `SAHMREALTIME`; it is not upstream
functionality or a reconstruction of Claudia Sahm's unemployment calculations.
The source diagnostic compares the latest three-month U3 average with its low
over the previous twelve months. The alarm boundary is 0.50 percentage points.
The author's explanation excludes the current month from that lookback.

Sources: [FRED series definition](https://fred.stlouisfed.org/series/SAHMREALTIME),
[author's calculation explanation](https://stayathomemacro.substack.com/p/the-sahm-rule-step-by-step),
[ALFRED original download](https://alfred.stlouisfed.org/series/downloaddata?seid=SAHMREALTIME).
The author page was readable through web discovery but direct capture returned
403; no raw author response was admitted. The native document reader actually
read the original archive README and captured FRED definition.

`load_sahm_vintage_archive` validates a bounded two-member original ZIP, exact
series/percentage-point/monthly/seasonally-adjusted metadata, requested vintage
labels and monthly observation grid. Negative points and observed zeros are
valid; empty/dot points remain unknown. Revisions in later vintages do not
replace earlier snapshots. The revised `SAHMCURRENT` series is rejected.

`monthly_sahm_states` selects only the expected prior calendar month from the
exact day-before-decision vintage. It requires actual XNYS month-end dates and
uses the actual exchange close, including early closes. A vintage is modeled
as available at 01:00 America/Chicago the following calendar day, strictly
before that decision. This is a conservative research clock, not certified
historical feed arrival. Missing current reference months/vintages never use
older observations or zero. `risk_high` has a stable nullable boolean schema.

The frozen local trading hypothesis uses 50% budget on a published alarm,
100% on known nonalarm, and original adaptive budget on unknown states. Sahm
and FRED do not prescribe or validate this investment rule. These common
macro states are not copied into stock-level Registry factors or stock ICs.
Supported SignalEngine and native hypothesis/config/backtest/bench owners
remain responsible for funded account evidence.

`sahm_vintage_native_20261117_v1` keeps the complete 2023Apr3–2026Sep30 account
window and original fixed cohort/cost/cash-settlement/no-dividend contract.
40/42 states are known; three consecutive 2024 alarm months are one episode.
Four native accounts/initial benches fail the 50%/25% target. This result
does not establish prediction, general recession timing or independent OOS.
