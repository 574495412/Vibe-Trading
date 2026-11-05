# Downloaded S&P 500 rolling-release data: coverage audit

Status: **available locally for limited diagnostics; not admitted for the
frozen US common-stock account**. No factor IC, portfolio return or economic
test was computed as part of this audit.

## Version and integrity

The [GitHub `data` release](https://github.com/Johnbrick123/sp500-data/releases/tag/data)
was obtained on 2026-11-02 UTC. Its release publication date is 2026-09-19,
but its core assets were updated 2026-10-31; this is not the separate
`snapshot-2026-10` release from October 1. The rolling release is mutable.
The 235,659,025-byte `prices.parquet` was independently hashed as
`65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26`.
All eight downloaded release assets matched the GitHub API's advertised sizes
and SHA-256 digests at retrieval. Four additional source files were retrieved at
the pinned repository commit `6738888cc01c5f78aba3a5fe24e85d8446ea0b19`;
that pin describes those source files, not proof that the release was generated
by that commit. File-specific URLs, sizes, hashes and retrieval times are in
`SP500_ROLLING_DATA_RECEIPT_20261031.json`.

Files are held locally under `data/sp500_20261031/`; the directory is ignored
by Git. GitHub reports no repository license. Permissions for the underlying
price sources and redistribution are unresolved; do not treat GitHub
availability as a data license or redistribute these files.

## Schema and coverage

* `prices.parquet`: 12,293,944 rows with `date`, `ticker`, `open`, `high`,
  `low`, `close`, `volume`, `adj_close`, `dividends`, `stock_splits`, `source`.
  There are no permanent-ID, cash-payment-date, merger consideration or
  point-in-time publication/revision columns in this price table.
* `members.parquet`: `date`, `ticker`; 1,523,200 rows but only **3,041**
  distinct snapshot dates. For example, 2022 contains 15 snapshot dates, not
  a daily universe. `membership_intervals.parquet` has `ticker`, `start`, `end`
  and 1,801 intervals; null `end` denotes an open interval. Interpreting spans
  as `[start, end)` reproduces every one of the 3,041 provided snapshots exactly.
  This is an internal consistency check, not independent proof of historical
  membership, announcements or information availability.
* A ticker example is `AAL-199702`, an interval from 1988-10-06 until the
  exclusive 1997-01-15 boundary; `AAL` has a distinct interval from 2015-03-23
  until the exclusive 2024-09-23 boundary. These labels cannot by themselves
  establish permanent security identity.

Expanding intervals against SPY bar dates as a **proxy**, rather than an
independently verified exchange calendar, yielded 2,779,184 member-days across
2004–2025. Of these, 131 lacked a positive finite adjusted close; 148,383 lacked
at least one positive finite OHLC field. Specifically, 2004 had 35,302 / 126,000
member-days with incomplete/nonpositive OHLC, and 2005 had 32,933 / 125,999.
The price-row joins and adjusted-close availability alone therefore do not
prove that an open could be traded. Full annual counts, source breakdowns and
the precise tests are in the JSON receipt. A later comparison against pinned
third-party `exchange_calendars` XNYS 4.13.2 found all 5,535 SPY dates over
2004–2025 aligned, with no missing, extra or duplicate dates and no missing or
nonpositive SPY open/close rows. See [the calendar receipt](SP500_CALENDAR_AUDIT_RECEIPT.json).
This checks the date proxy, not individual trading status, official exchange
certification, correct pricing or point-in-time availability. An official
calendar audit and security-specific halt checks remain outstanding.

The publisher's README says Yahoo OHLC are split-adjusted, whereas Tiingo,
WIKI and CRSP closes are as traded. The data also include carried/non-trading
observations. The supplied `no_trade_days.csv` has 3,019 entries and
`exit_gaps.csv` has eight entries; both are publisher labels requiring their
own audit. A positive open or close cannot automatically be treated as a raw,
executable price, nor can all OHLC be combined with separate splits without
checking their source-specific basis.

## Identity and event limits

Of 1,742 distinct interval labels, 367 exactly match the separate
`crsp_identity.csv` labels; 92 of those matched rows have `rivals > 0` and the
mapping's historical correctness is not independently verified. The other
1,375 labels do not exactly match that file. The pinned `perma_ids.csv` and
`series_carves.csv` each contain one row and `series_end.csv` eight rows;
the release `recycled_tickers.csv` contains only its header. This set does not
establish a complete, unambiguous time-varying security master, and an empty
recycled-ticker file is not evidence that no identity ambiguity exists.

The price table lacks payment dates, complete delisting terms and event
availability timestamps. Neither an observed last price nor a disappearance
from the index supplies cash settlement or a delisting return. The locally
available adjusted history and reconstructed membership are not, by themselves,
evidence of the values available to a historical decision maker.

## Reproduce

With the 12 files in `data/sp500_20261031/` and pandas/NumPy/pyarrow installed:

```sh
python agent/research/high_quality_factors/audit_sp500_release.py \
  --output /tmp/sp500_coverage_audit.json
```

The script verifies the expected size and SHA-256 of all 12 inputs against
the saved receipt before reading data, then writes aggregate checks. It rejects
missing or changed inputs. A digest match establishes correspondence with the
captured source, not data accuracy, independent PIT verification or permission
to redistribute. Its SPY-derived calendar must not be silently promoted to an
official exchange calendar.

To reproduce the later independent date comparison after installing
`exchange_calendars==4.13.2` and pyarrow:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/sp500_calendar_audit.py \
  --output /tmp/sp500_calendar_audit.json
```

The source price hash is checked both before and after reading the SPY rows.
