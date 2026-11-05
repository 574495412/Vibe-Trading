# 2005 next-open coverage supplement: frozen protocol

Defined 2026-11-03 before downloading or inspecting the 12 future-session
minute files and before counting this comparison. The already completed
two-date minute audit and the original S&P preflight are known; no candidate
factor IC, portfolio return or account result has been inspected. This is a
retrospective input-coverage audit only; it does not amend either frozen
candidate protocol or admit any data.

## Cohort and sources

Use the hash-fixed Johnbrick S&P membership intervals and daily prices already
used by `SP500_ADMISSION_PREFLIGHT_20261031.md`, XNYS calendar version
`exchange_calendars==4.13.2`, and the 12 last trading sessions in 2005 plus
their next XNYS sessions. On each signal day expand the source's `[start,end)`
membership intervals; use the exact source ticker string as the label, with
no inferred renaming, CIK join or label replacement. The source membership
snapshot was assembled after these dates and its point-in-time historical
vintage is not established.

For each next-session exact ticker/day observation, classify the daily
package's `open` as positive and finite or unavailable/invalid, retaining
missing values and zero/negative/non-finite observations separately. Inspect
the source flag and record it where present; do not use next-session prices
to select or exclude members. Compare the fixed revision
`ef1551b11d8ee3e35c7521cf36deee155b43e77d` of the public
`ggaddam/OHLCV-1m` dataset, exactly at the scheduled XNYS 09:30 New York
next-session bar start; require a unique bar with finite positive `open` and
`volume`. A duplicate 09:30 key is ambiguous even if its values agree and
cannot count as a candidate. A later regular-session bar is not an opening
bar. Source's 09:30 bar is an observed record, not proof of opening auction
participation, liquidity, real-time availability, execution or valid price.

Report the full cross tab of daily valid/invalid/absent open versus minute
no-bar/unique-valid/unique-invalid/duplicate at the exact 09:30 timestamp,
per session and over all 12 sessions, with all 12 original denominators,
missing labels and duplicate examples retained. Distinguish daily invalid
from missing; label and source matching are purely textual. A retrospective
same-label candidate count among missing/invalid daily opens is **not** a
matched security count or an executable/usable price count. Also compare
both open fields only as raw numeric level diagnostics, not economic
performance; because adjustment bases and identities may differ, no
particular discrepancy threshold is used to admit or repair a price.

Download only the 12 monthly shards containing the next-session timestamps,
at the pinned revision. Store third-party bytes exclusively under the
Git-ignored `data/` directory. Record source URLs, size and full SHA-256
obtained from the pinned revision's LFS metadata and independently verify
local bytes before and after reading. If any shard cannot be obtained or
verified, report it as missing and leave the affected month UNKNOWN; never
silently shrink the denominator or replace its missing rows with zeros.
Record the hash of this frozen protocol, source data, exact calendar dates,
software and calculation code, and every monthly result and exception.

## Limits

The minute-data publisher states a Finnhub origin, but the uploader's rights,
data vintage, ticker identity, adjustment basis, corporate-action history,
historical availability, delisting coverage, exchange status, fill quality,
and permission to reuse or redistribute have not been independently
established. The minute source lacks permanent security identifiers; ticker
equality is not identity, especially for retroactively renamed/recycled
symbols. A missing bar is not proof the security failed to trade. The minute
data will not be spliced into the account or used in the frozen S&P IC or
account gate by this audit, regardless of the observed coverage.
