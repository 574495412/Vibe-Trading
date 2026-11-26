# Original FactSet CPI preview inputs

This local native loader extends Vibe-Trading0.1.18's macro input preparation.
It is not an upstream feature or a strategy. Original FactSet publisher bytes
must state headline/core CPI **median**, YoY, NSA, the headline reference month,
survey collection and tomorrow's BLS date. Retrospective prior-month actuals,
charts, navigation, hidden text and descriptions cannot substitute. The core
survey count is unknown; the headline count is not assigned to core.

Canonical/structured/visible identities must agree. Date-only publication and
revision dates use next New York midnight as a conservative upper bound, then
a declared processing delay. No timezone is invented for a secondary schema's
naive timestamp. This is a modeled availability bound, not reported exact
publication, historical reception or certified original-byte/version history.
Post-release revisions are rejected. Any unavailable source remains unknown.

The supported `macro_surprises.admit_macro_surprises` owns initial BLS release
pairing, exact measurement matching and strictly pre-release forecasts. Use
FactSet median as the named provider/statistic, not Reuters/Bloomberg or a model
forecast. Raw differences are percentage points, not equity trading directions.
Common macro values do not create stock cross-sectional IC by replication.

The six consecutive January–June2024 releases in the source pilot provide an
input check, not continuous2023–2026 coverage, market-wide consensus, an account,
independent OOS or evidence that the50%/25% economic target is met. Keep source
coverage and historical delivery limitations in any later native strategy study.
