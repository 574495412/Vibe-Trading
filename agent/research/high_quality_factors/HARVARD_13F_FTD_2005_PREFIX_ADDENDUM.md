# Post-hoc eight-character prefix sensitivity

Fixed 2026-11-03 Asia/Shanghai **after** the first strict nine-character
comparison produced zero matches and subsequent field-length inspection found
that all 4,699,027 Harvard holdings rows filed in 2004–2005 have eight-character
`cusip` strings. The first strict [protocol](HARVARD_13F_FTD_2005_PROTOCOL.md)
and its 0/162 result remain unchanged. The [author's parser](https://dataverse.harvard.edu/api/access/datafile/4023993?format=original)
matches an original filing's CUSIP against target text with an optional trailing
digit; this describes the parser, not proof of an original filing's value.

For the **same 162 previously selected FTD label–signal-date observations**,
compare only the first eight characters of each nine-character FTD literal to
the Harvard string using exact case-sensitive text. Require a valid report date
not after filing date, and filing date strictly before the signal date. Count
label-date observations with zero/one-or-more prior filings, counts by signal
date, and number of distinct report dates. Within those 162 FTD observations,
separately count distinct eight-character prefixes that appear with more than
one different nine-character literal, as well as observations belonging to
such prefixes; preserve ambiguity, never choose among multiple literals. Do
not join to prices, extend a match across dates or retain CUSIP or fund-level
records in tracked artifacts. Original source hashes and the first receipt
must be checked before and after the scan.

This is an **after-observation sensitivity analysis**, not a frozen primary
result, security or issuer verification, CUSIP check-digit verification,
actual-availability check or investment evidence. Prefixes can collide,
fund filings may be incomplete or erroneous, and the retrospective Harvard
and SEC extracts do not prove when historical records were disseminated.
The author used CRSP prices and market capitalization to choose/validate the
underlying holdings; no CRSP-containing merged table is downloaded. The frozen
candidate and data-admission status remain UNKNOWN.
