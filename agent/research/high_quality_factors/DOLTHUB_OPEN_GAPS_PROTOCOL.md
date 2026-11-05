# Frozen DoltHub exact-label next-open gap check

Frozen on 2026-11-03 after inspecting DoltHub schema and the FB/SIVB/TWTR
examples, before inspecting any of the following 426 gap comparisons. This
is a data-only investigation; it does not compute a factor, return, IC, order
or account result and does not change either frozen research protocol.

Use the existing, hash-fixed 2026-10-31 S&P prices and membership-interval
files plus `exchange_calendars==4.13.2`. For each last XNYS session of each
month in 2011–2025, expand active source membership using `[start,end)` and
look retrospectively at the next session's price row. A gap is an absent,
null, non-finite or non-positive original `open`, independent of any next-day
source. Reproduce the prior annual preflight gap counts; a mismatch stops
the check. No future observation may change the signal-time membership.

For each next-session date containing at least one gap, query the public
DoltHub SQL API for **only** those exact labels on that date, using the
fixed Dolt revision `7r5hhqcc65mufo48tlpr29bbts05pu3m` via SQL `AS OF`.
Categorize each original gap as a unique positive, finite open; a returned
row with invalid open; no exact row; or query unavailable. A failed or
row-limited query is unavailable, never an absent row. Reject duplicates,
unexpected labels and dates, output truncation, malformed response schema or
hash changes. Record source hashes, requested SQL, response byte hashes,
every gap label/category and annual totals. Preserve provider errors instead
of filling them with zeros. No data is spliced into the runner.

Exact text equality is not a security identity: the current Dolt `symbol`
table already maps the reused `FB` ticker to a different ETF, while its 2022
price table contains a historical FB bar. The matching bar's price basis,
PIT vintage, liquidity, halt status, delisting proceeds and actual order
execution remain unknown. An observed positive open is not a fill or proof of
the same issuer or security. The database begins in 2011 and cannot supply
the frozen 2004 warm-up or 2005–2010 signals. The public provider's stock
history source and underlying usage permissions require independent review.
