# French momentum winner portfolio: frozen long-only reference protocol

Frozen on 2026-11-03 before downloading or inspecting the French 10-portfolio
return file. This is an additional **published aggregate reference**; it does
not alter the frozen 252/21 daily-bar candidate, its data-admission rules or
its account and economic gates. After the initial calculation, the cost
sentence below was clarified to say "unknown" explicitly; the source,
sample, benchmark and calculations were not changed.

## Source and meaning

Download and retain the complete original ZIP at the official French library
[10 portfolios formed monthly on momentum](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_10_port_form_pr_12_2.html),
CSV URL:
`https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/10_Portfolios_Prior_12_2_CSV.zip`.
Save the retrieval time, URL, byte length, SHA-256 and embedded CRSP vintage;
do not silently replace the file on a subsequent rerun. Only use the
publisher's monthly **equal-weighted** return panel, monthly `Hi PRIOR` column
and the other nine deciles from that same panel and same file. Abort as
UNKNOWN if these named sections or columns cannot be verified. Source text
states the 10 portfolios use NYSE prior (2–12) return decile breakpoints,
and include eligible NYSE, AMEX and Nasdaq stocks; a month-t return follows
formation at the end of month t-1. They are calendar-month signals, not
the research implementation's 252/21 trading-session formula.

The sole derived comparator is the **equal-weighted average of the 10
published equal-weighted decile returns each month**. It weights portfolios,
not individual securities: NYSE breakpoints do not imply equal stock counts
in the combined exchange universe. Do not call it the equal-stock-weighted
market or the frozen account benchmark. It is not a publisher-supplied
benchmark and does not claim an investable or costed strategy.

Published monthly returns are percent from one month end to the next. We have
not established how portfolio transaction, market-impact or execution costs
are treated; the cost treatment is **unknown**. Do not assign the project's 10 bps,
infer costs from returns, label any figure net, or use the series to establish
actual opening fills, a broker ledger or live trading readiness. They are
widely published historical figures, not an independent out-of-sample test.

## Fixed checks and calculations

1. Parse the ZIP offline without extractions or network. Require exactly the
   expected monthly equal-weighted panel, 10 labelled decile columns and
   unique, sorted year-month rows. Verify the input hash before processing.
   A malformed row or duplicate date is an error; `-99.99` and `-999` are
   missing, not returns. Retain missing cells and missing months explicitly.
2. Evaluate all 252 months from 2005-01 through 2025-12, and report each
   calendar year plus the fixed 2005–2017, 2018–2021 and 2022–2025 windows.
   Missing data never become zero. A comparator for a month is unavailable if
   any of its 10 component returns is missing. Preserve expected and observed
   counts per window and list missing months.
3. On paired months calculate `winner - decile_average` in **percentage
   points per month**. Summarize the winner and comparator arithmetic means,
   twelve times their monthly means, the spread's mean and twelve times its
   mean, and the fraction of paired months where the winner is strictly higher.
   Record all negative years and windows; no filtering by results, no
   compounding of spreads and no significance or parameter claims.
4. Save all 252 rows, per-year/window denominators, source metadata, input
   hash and code/runtime versions in a JSON receipt plus a readable report.
   A missing cell is UNKNOWN, not a profitable return. The file's vintage may
   differ from previously downloaded French reference data and must be stated;
   no splice across revised files.

This reference is economically more relevant to a long-only candidate than a
published winner-minus-loser series, but its construction differs from the
candidate and its decile-average comparator differs from the mandated
equal-stock universe. It cannot satisfy or reject any candidate research
gate, verify per-security returns, execution, costs, or account performance.
