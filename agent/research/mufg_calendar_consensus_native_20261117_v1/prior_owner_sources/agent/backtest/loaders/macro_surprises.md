# Native macro release, forecast and monthly-state inputs

These are local extensions on Vibe-Trading0.1.18, not an upstream investment
strategy. `admit_macro_surprises` retains its original implementation and exact
measurement/provider/statistic, immutable initial-release and strictly
pre-publication forecast rules. Latest incompatible snapshots stay unknown.
Revisions, later article retrospective numbers and model estimates cannot
replace the original release consensus.

`monthly_macro_surprise_states` reads this owner at each actual completed XNYS
month-end close. It selects the latest visible original series/reference before
checking forecast coverage and requires reference month=decision month minus1.
A missing latest forecast or stale actual never falls back to an older matched
surprise. Zero is known, nonpositive surprise; missing is not zero. Decimal
comparison preserves the sign of source observations. The output has no stock
scores, portfolio weights, account returns or cross-sectional factor claim.

The FactSet full-window study explicitly freezes actual venue close. Previous
formation metadata used close+5minutes. The independent audit keeps both clocks
and verifies that their source information sets are equal for all42decisions;
the timestamps are not identical. Do not generalize that equivalence to future
intraday/news inputs without a new availability audit. Native month-end
validation accounts for early closes and DST.

Public source date/revision bounds and hashes cannot certify historical first
receipt, original historical bytes, full revisions, continuous media/consensus
coverage or an automatic classifier existing then. Before funding a rule,
freeze source support, unknown fallback, market contract and matched controls,
then use the supported SignalEngine/hypothesis/config/backtest/actualbench chain.
The27known/15unknown states in`factset_cpi_window_native_20261116_v2` fail its
32known gate;the pilot and this input result supply no new funded performance.
