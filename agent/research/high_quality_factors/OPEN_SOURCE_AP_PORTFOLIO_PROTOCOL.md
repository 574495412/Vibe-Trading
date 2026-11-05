# OpenSourceAP Mom12m published portfolios: frozen reference protocol

Frozen 2026-11-03, before downloading or inspecting any portfolio returns in
this release. This is a separate publisher-output arithmetic and coverage
check. It does not change the project’s 252/21-session candidate, historical
cash-account contract, research thresholds or sample periods.

## Sources and definitions

Use the authors’ 2026.10 dataset revision
`ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40` from the official
[OpenSourceAP dataset](https://huggingface.co/datasets/OpenSourceAP/CrossSection):
`Portfolios/Full Sets OP/PredictorPortsFull.parquet` and
`Portfolios/Full Sets OP/PredictorLSretWide.parquet`. Preserve full downloaded
bytes under the ignored `data/open_source_ap/` directory and record each file's
SHA-256, length, URI, revision, retrieval time and software version. Use the
same release’s already downloaded `SignalDoc.csv` for metadata and verify its
hash. Data are CC BY 4.0; cite Chen and Zimmermann (2022) and indicate changes.
The separately licensed code does not establish rights to underlying CRSP rows.

Fix `signalname = Mom12m`; retain only portfolios `01`, `10` and `LS` in the
long file and the `Mom12m` column in the wide file. `SignalDoc.csv` identifies
Jegadeesh–Titman momentum, sign +1, equal stock weights, 0.1 extreme quantile,
portfolio period 3 and start month 6. Verify those values from the local
metadata; abort if they differ. The author's pinned
[portfolio code](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Portfolios/Code/01_PortfolioFunction.R)
uses March, June, September and December signal-update months, and takes the
highest minus lowest sorted portfolios. Its missing-data and cohort handling
are source conventions, not those of the project's 252/21 candidate. Avoid
asserting the publisher output is net of costs, a broker fill, a NAV return or
an executable strategy; transaction and short-borrow costs are not provided
in the cited release documentation.

The release notes define `ret` in percent per month. Per the authors’
[FAQ](https://www.openassetpricing.com/faq/), portfolio `date` is the last
trading session of the month and returns run from the preceding month-end
close to that date. Do not treat dates as signal timestamps or independently
verified trading sessions.

## Prespecified checks and output

Use all calendar months 2005-01 through 2025-12, fixed before seeing any
returns. Report each year and the existing 2005–2017, 2018–2021, 2022–2025
windows; 2022–2025 is OOS only relative to this project's calendar and is not
academic out-of-sample evidence for a published, repeatedly observed factor.

For each month check `ret(LS) = ret(10) - ret(01)` and the separately shipped
wide `Mom12m` equals long-file `LS`, both within absolute `1e-8` percentage
points. The two files are publisher-derived outputs of the same pipeline,
not independent stock-level replications. Map dates to calendar months and
require matching exact dates for all four inputs. Duplicate portfolio/date or
wide dates, malformed dates, labels outside `01`–`10` and `LS` for this signal, or
non-finite non-null numbers must fail; null or absent data are unavailable,
never zero-filled, and their dates and group counts must be retained. A month
with any unavailable input is UNKNOWN; a mismatch above tolerance is FAIL;
otherwise that month is PASS. Overall status is FAIL if any comparison fails,
otherwise UNKNOWN if any expected month is unavailable, otherwise PASS.

Report monthly observed arithmetic mean of each series and 12 times that mean
as annualized arithmetic percent for the three periods and each year, with
expected, observed and missing counts; retain negative and undefined results.
Do not compound a long-short spread into account NAV, select a favorable
subperiod, calculate statistical significance, optimize, or omit failed
months. Annualized arithmetic means describe only observed months if coverage
is incomplete. Store the entire per-month result, all failure and missing
details, input hashes and summary in a JSON receipt, and a readable report.
Offline reruns must verify recorded hashes before parsing.

## Evidence boundary

This checks consistency of released aggregate numbers, not how constituent
returns were obtained. It does not validate security identity, historical
vintages, delistings, spreads, fees, borrow costs, execution prices or the
project's long-only account. The release migrated CRSP data to CIZ and was
revised after the measured historical dates. Original-paper results and
published portfolio data were already known before this calibration; the
calibration is not an independent forward test. Positive results cannot
promote the frozen candidate or satisfy any account, paper or production gate.
