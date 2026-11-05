# Data discovery receipt

Research date: 2026-11-02. No candidate performance was calculated from these
sources. Publicly available does not imply complete, point-in-time or licensed
for a particular use. No dataset has yet passed the frozen contract.

## Existing loader

The Vibe-Trading S&P 500 loader reconstructs history using current constituents.
It cannot establish historical membership or delisting coverage and is not an
eligible source for the frozen evaluation.

## Public candidates

* [fja05680/sp500](https://github.com/fja05680/sp500) publishes a historical
  S&P 500 membership list since 1996. Its README explains the original source
  and updates and warns that Wikipedia changes are incomplete. It does not by
  itself provide a complete executable-price, permanent-ID, corporate-action
  and delisting dataset. Membership alone does not meet the contract's US
  exchange-wide common-stock universe.
* [Johnbrick123/sp500-data, October 2026 snapshot](https://github.com/Johnbrick123/sp500-data/releases/tag/snapshot-2026-10):
  its [verification report](https://github.com/Johnbrick123/sp500-data/releases/download/snapshot-2026-10/verification_report.txt)
  reports price coverage of 320/494 constituents on 2005-01-03, 386/493 in
  2008, 407/495 in 2010 and 456/496 in 2015. These are publisher-reported
  figures, not an independent data audit. The snapshot reports ticker-reuse
  cases, and the [versioned source README](https://github.com/Johnbrick123/sp500-data/blob/0ee881754cf642dc0bb2c577aa635d4aa5fa8495/README.md)
  describes mixed price conventions; e.g. Yahoo OHLC are split-adjusted, so
  they cannot automatically be used as unadjusted executions with separate
  corporate-action accounting. It covers an index universe, not all US common
  stocks; code and underlying data licenses remain unverified. Later versions
  must be audited separately, not conflated with this snapshot.

  The release API reports SHA-256
  `2662a45c8f74144f17da208f3db45e7cd0efefd5c87cf9f95f166b90960ab94f`
  for `prices.parquet` and
  `8b0537814ea8685af4832d07934a87fdae7c94f27e6812477ce326e9dcc9ecb3`
  for `membership_intervals.parquet`. These are publisher metadata only: the
  full files have not been downloaded or independently hashed. The API reports
  the release as mutable; any later use requires verifying the actual files.
* [tenicho/data-cleaning](https://github.com/tenicho/data-cleaning) describes a
  Sharadar-derived US equity pipeline with permanent IDs and corporate actions.
  Its built data are gitignored and rebuilding requires a Sharadar key; this
  project has not obtained or independently audited that panel. The author
  explicitly notes that exchange metadata are current rather than historical,
  that filtering may remove real failures, and that some split discrepancies
  remain unexplained. It is a lead for a licensed data audit, not an accepted
  substitute for the frozen contract.
* [CRSP US Stock](https://www.crsp.org/research/crsp-us-stock-databases-2025-layout/)
  and [Nasdaq Data Link Sharadar SEP](https://data.nasdaq.com/databases/SEP/documentation?anchor=sample-data)
  are potential licensed sources with relevant historical security and event
  coverage. Access, specific fields, temporal availability, licensing and
  actual files have not been verified here. Neither is accepted merely because
  the vendor describes it as comprehensive.

## Required before an economic run

Obtain and independently check a data version against the protocol's universe,
permanent IDs, history, executable prices, corporate actions and delistings;
record its license, hash, coverage, event-level spot checks and unresolved
exceptions. Do not silently substitute a current-constituent or incomplete
dataset or mix snapshots. Until then the data and economic gates are unknown.
