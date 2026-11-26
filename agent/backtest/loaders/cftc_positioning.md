# CFTC Legacy net-position inputs and modeled availability

This is a local Vibe-Trading0.1.18 extension. The external method reference is
QuantConnect's current official CFTC documentation, pinned by original HTML
SHA. Its teaching example uses the sign of noncommercial net E-mini S&P500
positions to trade SPY long/short. No profitability or original2020environment
is certified. The GitHub commit API request returned403 and was not retried;
this source is not called commit-pinned GitHub code. The QC data wrapper's
default report variant is not independently certified by the documentation.

`parse_legacy_cftc_archives` explicitly chooses original CFTC Legacy futures-only
year files, contract13874A, exact E-MINI S&P500 identity and contract counts.
It does not substitute TFF categories, futures/options combined, or the13874+
micro-consolidated series mentioned in the May2023 source announcement. Net is
noncommercial long minus short, excluding spreading. Missing/invalid latest
counts remain unknown rows. A bounded unencrypted single annual.txt is read
without extracting or executing files; hashes/receipt identity are required.
Only selected observations through the requested cutoff enter arithmetic.

`parse_cftc_special_publications` reads both2025postponement schedules and
dated2023ION catch-up notices. Where intended schedules disagree, the maximum
publication day is retained as a conservative bound, not certified actual
publication. Original scheduled Friday minus3days binds the ION report date.
The current source yields24bindings, including seven ION paragraphs and two
2025schedule versions. Special source values are not portfolio returns.

`monthly_cftc_position_states` reads actual XNYS month-end closes. Normal modeled
availability is report-date+10calendar days at16:30NewYork: the official usual
three-day Friday release plus an extra week and one hour. This is a declared
research buffer, not a historical release timestamp. Special dates use the
maximum of that buffer and the next NewYork day01:00 after the conservative
publication-day bound. Known exceptional periods require explicit bindings;
missing bindings cannot silently use the ordinary schedule. Reports older than
21calendar days, missing latest counts and exactly zero net remain unknown or
neutral, without resurrecting an older direction.

CFTC states that a complete historical release-date list is unavailable beyond
the recent13months. Current year ZIPs may contain revisions and do not certify
original historical bytes, categories or first delivery. Neither conservative
delay nor a source hash repairs that limitation. Source support, causal-prefix
checks and explicit assumptions remain separate from economic validation.

The local research adapter uses negative net as0.5budget, positive as1.0 and
unknown as the original adaptive budget on an unchanged stock-ranking strategy.
This cash-only monthly basket differs from QC's SPY+1/−1 example. Allocation
belongs to the supported SignalEngine/native account lifecycle, not this input
module; a common state is not copied into hundreds of cross-sectional IC rows.
The initial study has243valid weekly rows and39/42known monthly states, with
35negative/four positive and three stale shutdown-period states. Four conditional
native accounts and actual benches, not this input table, own return evidence.
Those four completed accounts reject the fixed local hypothesis: standard
net calendarCAGR19.75%/maxDD21.89%,stress17.40%/22.51%,versus unchanged original
34.40%/19.98% and matched full-control38.65%/22.81%. No parameter/sign rescue
or stock-factor acceptance follows this result.
