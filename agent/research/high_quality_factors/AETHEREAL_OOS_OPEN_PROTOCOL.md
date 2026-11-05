# Aethereal/Johnbrick OOS next-open data diagnostic

Frozen before comparing the two files, 2026-11-03 Asia/Shanghai. This is a
retrospective source-quality diagnostic, not a factor, signal, account or
performance evaluation. The source describes its prices as free for research
and education and explicitly states it contains only current S&P 500 members.
Its underlying vendor, publication history and price-adjustment convention for
`open` have not been established. Do not infer independent sources, historical
stock membership, a permanent security identity or a tradable opening auction.

For every last XNYS trading session of each month in 2022–2025, take all
Johnbrick `membership_intervals.parquet` labels whose `[start,end)` interval
contains that session, interpreting a missing end as open-ended. Pair by exact, unmodified ticker string and date with
the next XNYS session's record in each price file, including 2026-01-02 for the
last decision. Duplicate rows are ambiguous and cannot count as valid. Count
all target label-date pairs, missing rows, ambiguous rows, nonfinite/nonpositive
opens, and valid values in each file. For pairs with exactly one valid row in
both files, compare the opens at fixed `math.isclose(rel_tol=1e-6,
abs_tol=0.01)` and group results by the Johnbrick source field; the tolerance
is only a reporting convention, not a validated tick size, provenance test,
or a criterion for joining prices into a backtest. Preserve all target and
missing counts. Inferred renames and suffix normalization are prohibited.

Pinned local inputs:

* Aethereal `sp500-stock-prices.parquet`, 44,560,362 bytes,
  SHA-256 `07eedb3d00d061e33293d95ffd8e21667b5ed418520618f29f236314b202fe43`.
* Johnbrick `prices.parquet`, 235,659,025 bytes,
  SHA-256 `65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26`.
* Johnbrick `membership_intervals.parquet`, 36,131 bytes,
  SHA-256 `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.

Because the universe is an S&P 500 index subset and Aethereal uses a current
constituent list, no result can establish coverage of the frozen all-US common
stock universe or historical delistings. A matching open is not confirmation
of a security or fill, and mismatches can reflect adjustment conventions rather
than erroneous data. No target pair may be incorporated in the frozen account
without separately satisfying all source and identity requirements.
