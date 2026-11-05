# Harvard 13F and SEC FTD: 2005 retrospective CUSIP observation diagnostic

Fixed 2026-11-03 Asia/Shanghai before downloading or inspecting the Harvard
Parquet file or calculating this comparison. **Exploratory, NOT_ADMITTED**:
the 713 candidates and the 162 FTD nine-character observations were already
known; this is neither a new factor hypothesis nor an economic backtest.

Use only the Harvard Dataverse [1999–2017 SEC Form 13F parsed holdings
dataset](https://doi.org/10.7910/DVN/ZRH3EU), version 1.1, file ID 4023999,
`scrape_parsed.parquet`, and the already pinned five SEC FTD archives and
713 candidate observations from [the existing SEC FTD
protocol](SEC_FTD_2005_IDENTITY_PROTOCOL.md). The Harvard file is marked
CC0 1.0 by its publisher; its documented construction used CRSP prices and
market-cap data for candidate selection and quality checks. Do not obtain or
use the separate Harvard `out_scrape.parquet` file with CRSP price and PERMNO
fields. Do not infer data independence from the CC0 label.

First independently reconstruct exactly the prior 162 observations classified
as one exact candidate-symbol and next-session FTD row with a nine-character
CUSIP. Preserve the literal CUSIP privately in memory, never normalize it,
and require the original 713 pair classifications to agree with the earlier
pinned output. For each of those 162 label–signal-date pairs, find Harvard
13F holding records whose literal CUSIP is exactly equal, whose filing date is
strictly earlier than the signal date and whose report date is not later than
the filing date. No assumptions about market-hour availability, issuer CIK,
security class, cross-date continuity or FTD publication time are allowed.
We count label-date pairs with zero or at least one qualifying filing and the
number of distinct report dates represented; preserve missing and duplicates.
If schema types or dates are incompatible or integrity checks fail, stop and
report without silently coercing ambiguous identifiers. All byte hashes and
source versions must be recorded; row-level CUSIPs and fund holdings remain
in Git-ignored data, not output in reports or tracked receipts.

13F manager CIK identifies the *fund filer*, not the issuer. A filing may
omit holdings, include errors, be amended, or cover a different security with
the same historical text. The Harvard extract is a retrospective 2020 release,
not a timestamped archive of its historical versions. The SEC FTD source is
likewise a later extract, pre-2008 threshold-limited and contains no certified
publication time. This source comparison cannot establish ticker-to-security
identity, listing or delisting status, execution prices, cash distributions,
factor validity, or the frozen 2004–2025 US-wide data contract. No prices,
signals, strategy returns, parameter decisions or account trades are computed.
