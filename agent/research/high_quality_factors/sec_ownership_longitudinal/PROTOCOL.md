# Longitudinal public issuer-label coverage audit

Written on 2026-11-03 before computing this audit. This is a data-only
investigation; it does not compute factor values, returns, IC, investment
selections or backtests. It does not alter the frozen S&P diagnostic's UNKNOWN
admission status.

Correction before rerunning: the initial implementation used `strip('"')`,
which could remove a one-sided quote. The corrected implementation removes
matching outer quote pairs repeatedly, leaving any unmatched quote intact.
The initial protocol, implementation and receipt are retained as
`PROTOCOL_before_quote_correction.md`, `audit_before_quote_correction.txt`
and `receipt_before_quote_correction.json`.

Use the fixed Hugging Face dataset revision
`a9c886a49b957fa9a8d2382985a13d123c2c2757`, table `insider_filings`, years
2006--2025 and its `snapshot.json`; verify the manifest SHA-256
`b21f03ff5e346ab1a7a6fe4ca6910de9e9fd1aec23a69439eab4cee7f2547095`, and
each annual file's stated byte length and SHA-256 before and after processing.
Use only the hash-fixed Johnbrick membership interval table already audited
at SHA-256 `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
Generate the last XNYS session of each month, 2006--2025, with the project's
independently checked `exchange_calendars==4.13.2` calendar. The archive has
no 2005 table and cannot cover the warm-up or initial 2005 signal period.

For each active membership source label on that signal date, count distinct
issuer CIKs in filing rows from the trailing 12 calendar months
`[signal_date - 12 months, signal_date)`. The upper endpoint is strict, so
same-day filings cannot enter. For each 2006 month whose 12-month window
begins in 2005, record incomplete lookback explicitly: no absence
claim is possible. Do not propagate a match beyond this observation window.
Strip whitespace and repeatedly remove only matching outer ASCII quote pairs
from the filer's original ticker text; otherwise use exact, case-sensitive
text. Count entries with a remaining outer quote. Do not use `resolvedTicker`,
which can select one of several classes. Normalize decimal CIKs by zero
padding to 10 digits. Empty/malformed issuer CIKs are unusable and counted.
Use distinct CIKs, not distinct filings, to classify every member-label/date
as `one`, `multiple`, or `none`; retain all exceptions and yearly denominators
plus month-level counts. Duplicate active source-label intervals fail closed.

`availableAt` is checked separately for the publisher's stated quarterly
filing-date end-of-day rule; it is not used to infer precise SEC acceptance
time. The count of any other availability source, missing values and rule
disagreements is retained. Data are publisher-derived, not independently
verified against each SEC filing. Names are issuer-level clues: a matching
filing does not establish an unambiguous security, continuity, price identity,
the full universe or contemporaneous availability of this 2026 extract.
Known membership or price adjustment vintages are not established here.
Do not turn coverage counts or a unique CIK into a trading universe mask.
