# SEC N-PORT original-filings spot check: fixed selection protocol

Defined before selecting the sample on 2026-11-03 Asia/Shanghai. This is a
small diagnostic of a retrospective SEC bulk extract, not a security-master
admission, trading test or economic outcome. The original 505-label target,
filing-date rules and exact joins are those in the pinned
`SEC_NPORT_2022Q1_IDENTITY_PROTOCOL.md`; its later EC/nonzero sensitivity is
explicitly post-hoc and does not replace its all-asset primary results.

Using the fixed 2022Q1 archive and frozen 2022-03-31 target labels, retain
the sensitivity's `ASSET_CAT=EC`, literal nine-character CUSIP other than
`000000000`, and all qualifying exact ticker observations. Group distinct
CUSIP strings per ticker without normalizing or inferring security identity.
Select the first three ticker strings in Unicode code-point order among
tickers with exactly one CUSIP and the first three among those with multiple
CUSIPs. For each one-value ticker select its sole value; for each multi-value
ticker select its first two distinct CUSIPs in the same lexical order.

For each selected ticker/CUSIP pair choose the first record by ascending
`(FILING_DATE, ACCESSION_NUMBER, HOLDING_ID)`. Ties at that exact key with
different source rows are retained as ambiguous, not silently resolved.
Record the complete selection and hash before requesting original filings.
Do not change the selection if a filing cannot be retrieved, fails to parse,
has a late acceptance timestamp, or contradicts the bulk extract. Record all
such cases including missing or unknown data. Multiple selected pairs can
belong to the same filing; count source comparisons at both pair and unique
accession grain.

For each distinct selected accession, use SEC accession-index metadata to
identify fund registrant CIK, `FILING_DATE`, EDGAR acceptance timestamp and
the exact primary N-PORT XML. Compare each selected extracted holding's raw
ticker, raw CUSIP, `ASSET_CAT`, accession, report date and filer CIK against
the original SEC XML and index. Match ticker and CUSIP jointly within a single
`invstOrSec`, preserving duplicates and discrepancies; `HOLDING_ID` is an SEC
bulk-extract key, not assumed to exist inside original XML. A match to a
filing proves no relationship to a price series, security master, exchange,
cash payout or continuous validity. Report actual observed date strings and
timestamp offsets without guessing a time zone where unspecified; verify SEC
clock convention separately before making any intraday conclusion.

Use a truthful research user agent, serial requests well below SEC published
limits, and no authentication bypass. If the SEC refuses automated access or
returns 403, stop that channel; do not circumvent restrictions. Data can only
be used as local evidence after recording URL, retrieval time, HTTP status and
source-bytes hash, plus the archive and protocol hashes. Missing original
documents, inaccessible indexes, amended rows, multiple matching holdings,
unsupported formats and uncertain dissemination remain UNKNOWN. This limited
sample is not representative of all 505 labels or US common stocks and does
not establish PIT data-vintage completeness or economic quality.
