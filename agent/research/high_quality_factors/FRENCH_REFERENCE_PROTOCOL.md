# French daily MOM reference: frozen arithmetic protocol

Frozen 2026-11-03 (Asia/Shanghai), before downloading or inspecting this
reference series. This independent calibration does not modify the original
candidate, research contract or promotion gates.

## Sources and scope

Use the current Kenneth French US daily Momentum Factor CSV ZIP at
<https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip>.
The [official daily construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor_daily.html)
is half the sum of small/high and big/high returns minus half the sum of
small/low and big/low returns, using daily size and momentum sorts. This is a
published long-short aggregate, not the project's stock-level signal, portfolio,
execution account, or a source-faithful replication of the constituent stocks.

For date completeness only, use the contemporaneously downloaded official
[Fama/French three factors daily CSV ZIP](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip).
Its dates are a reference trading calendar, not independent confirmation of
missing trading days; a date absent from both files cannot be detected. Save
both raw ZIP bytes unchanged under the ignored root `data/high_quality_factors/`
and record retrieval time, paths, SHA-256 and embedded publisher descriptions.
Do not mix vintages or silently replace a pinned input when rerunning.

## Fixed calculation

- Read the MOM column directly from the original ZIP; values are daily percent,
  not decimal fractions. Use all reported values including negative ones.
- Windows, inclusive: 2005-01-01–2017-12-31, 2018-01-01–2021-12-31,
  2022-01-01–2025-12-31. Report each window and each calendar year in them.
- Daily mean is the arithmetic mean of observed nonmissing daily percent values;
  annualized arithmetic mean is exactly 252 times that mean, in percent per
  year. It is not compounded return, CAGR, net performance or an account NAV.
- Treat the library's `-99.99` and `-999` as missing, retaining their exact
  original tokens in the audit. Empty or invalid numeric cells are reported;
  they are not zero. Do not silently drop duplicate, malformed or out-of-order
  dates. Fail closed on duplicate dates or unexpected malformed data rows.
- Report date ranges, count and dates of missing values, duplicates and dates
  present in only one of the two official files in each period; report annual
  observation counts and missing counts. Missing input or calendar discrepancy
  makes a period incomplete and must remain visible; means describe observed
  values only and cannot be treated as complete. Preserve unrounded sums for
  calculation and retain negative results; no changing dates, signs, signals,
  annualization or thresholds after viewing results.
- Save a JSON receipt containing the formula, source metadata and all checks,
  and a human-readable annual and window table. Code must verify pinned hashes
  before producing results, parse the CSV directly from ZIP without network,
  and support an independent rerun from the retained raw files.

## Interpretation

The 2022–2025 slice is labeled OOS only relative to the project's frozen
calendar; this published factor and these years are widely observed and are
not an academically independent out-of-sample experiment. Aggregate data
cannot establish constituent identity, point-in-time membership, delisting
cash flows, transaction costs, executable fills, or account performance. The
French library can revise its full history and switched US research source
from CRSP FIZ to CIZ beginning with its January 2025 release; record the raw
file vintage and do not splice other vintages or apply the monthly dividend
convention claim to this daily series without independent evidence.
