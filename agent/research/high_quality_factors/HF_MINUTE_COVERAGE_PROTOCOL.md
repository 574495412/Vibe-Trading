# Frozen two-date minute-data quality check

Defined on 2026-11-03 after inspecting the dataset card, file metadata and
the specific AAPL, IBM, LEH, SIVB and TWTR rows discussed below. No factor,
forward return, or portfolio result has been inspected. This is a targeted
source quality check, not a random sample or the frozen factor diagnostic.

Use the previously downloaded Hugging Face `ggaddam/OHLCV-1m` revision
`ef1551b11d8ee3e35c7521cf36deee155b43e77d`: 2005-01 and 2023-03 files.
Verify their local SHA-256 against the resolver's stated SHA-256, before and
after reading. Their publisher describes them as copied from a Finnhub-sourced
dataset. No dataset license, data-vintage history, complete delisted coverage,
price adjustment rule, permanent ID or corporate-action data is specified.

For dates 2005-01-03 and 2023-03-10, define the source-label universe using
the hash-fixed S&P membership interval file and `[start,end)` semantics. Use
the NYSE trading session calendar to convert each local regular session open
to UTC. Each minute bar timestamp means the start of a minute according to the
publisher, and the local calendar date—not the UTC date—determines the day.
For every active source label count: (a) any row on the local day; (b) any row
during regular trading hours; (c) rows at exactly the scheduled 09:30 session
open; (d) 09:30 rows with finite positive open and volume; (e) multiple rows at
09:30; and (f) no 09:30 row but at least one later regular-session row. Preserve
denominators, unmatched labels, duplicate labels, and the first available
regular bar for five fixed examples: AAPL/IBM/LEH on 2005-01-03 and SIVB/AAPL
on 2023-03-10. Examples are queried by the exact strings listed, independently
of whether those strings occur in the membership table; they never enter the
coverage denominator when absent from that table. A source label is just
text: no identity mapping or label rewrite.

The dates and sample tickers are targeted; SIVB is a known halt case, so no
accuracy or coverage rate for other dates may be inferred. A positive 09:30
bar is not proof of opening auction participation, fill price, tradability,
historical publication, or bar validity. A later first bar is not an opening
price. Missing bars are unknown, not zero-volume events. A cross-source match
is not verified security identity. The second sample includes SIVB's halt but
cannot distinguish trade timestamps within its last minute. Do not use this
audit to construct factor prices, fill missing values, adjust returns, promote
the dataset, or run the frozen S&P signal diagnostic.
