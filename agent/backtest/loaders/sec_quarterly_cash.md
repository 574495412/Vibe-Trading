# Local quarterly cash and investments input

`quarterly_cash_records` reuses the native cash fact index and point-field
validation, binding each quarter/annual report's current fiscal endpoint,
accession/form/filed date and acceptance+1h. Only USD point Assets and literal
CashCashEquivalentsAndShortTermInvestments or two explicit disjoint components
qualify. A present invalid combined field cannot use components as fallback.
Combined/component disagreements and cash>assets stay unknown. Cash zero is
valid; absent short-term investments is not zero. No flow/YTD fields allowed.

`select_quarterly_cash` selects the latest known fiscal report, including
amendments; a missing latest report invalidates the old observation. Values
expire after the source publication month plus two calendar months, or183days
from the fiscal endpoint. Publication-month labels use New York, not UTC.
10K balance-sheet points are valid quarterly-end observations; no Q4flows or
annual duration are synthesized. Current source hashes do not certify vintages.

This is a local adaptation of OpenSourceAP Cash@9f053398c4995651d822e90d81526d0644c6f3e5,
not the source's RDQ/Compustat/monthly-duplicate reconstruction. Its source
singleton rdq groups are dropped before expansion; unique SEC accessions are
not falsely duplicated to imitate that step. The raw source code stays read
only. Existing Registry `fund_cash_to_assets` can compute the numerical ratio
and cross-sectional transform, with this explicitly broader cash+short-term
investment input. This is not a new formula or independent alpha definition.

Input admission and factor diagnostics do not provide funded returns. Keep
same source-field scope and native account comparison under a frozen protocol.
