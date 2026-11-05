# Published monthly momentum series: comparison protocol

Frozen 2026-11-03 before obtaining or inspecting the monthly French momentum
file or calculating this comparison. The separate daily French reference and
the OpenSourceAP annualized arithmetic summaries were already observed, so
this is not a blind test, preregistered discovery, or independent OOS result.
The original 252/21 candidate and its account protocol are unchanged.

## Inputs and semantics

Use the already hash-pinned OpenSourceAP 2026.10
`ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40` publisher portfolio wide file,
`Mom12m` only, and newly download the official monthly French MOM CSV ZIP
from https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_CSV.zip.
Retain exact downloaded bytes in the ignored research data directory, record
both files' hashes, sizes, URLs, release descriptions and runtime versions,
and pin hashes in the comparison program before any calculation. Abort if the
French source is not a 202609 CRSP vintage, matching the existing French daily
snapshot's vendor vintage, or if the OpenSourceAP file differs from the
previous receipt. Both are CIZ-era; this is not proof that publisher inputs
had identical underlying record vintages or subsequent revisions.

The French publisher's monthly factor uses value-weighted portfolios from
independent size and prior-return sorts and 30/70 NYSE breakpoints, formed
monthly: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html.
OpenSourceAP's selected publisher portfolio uses equal-stock weights, extreme
10% groups and a 3-month update period; its monthly returns cover prior
month-end close to stated month-end close:
https://www.openassetpricing.com/faq/. Both files report monthly percent but
their stock coverage, weighting, signal, formation, vintages and implementation
can differ. Do not compound daily French spreads into a monthly factor, assume
these are identical portfolios, or attribute any difference to a specific
design feature without further evidence. Neither series is a funded account
or a net return; costs and executable fills are not supplied.

## Comparison fixed in advance

- Use every calendar month January 2005 through December 2025, with fixed
  windows 2005–2017, 2018–2021, 2022–2025. Report every annual year as well.
- Match only by YYYY-MM. Treat publisher missing sentinels -99.99 and -999 as
  missing, never as zero. Reject duplicate/malformed dates, invalid numeric
  tokens and nonfinite values. Record each source's missing or absent month,
  and status UNKNOWN for incomplete pairs; no exclusion based on a return's
  magnitude, sign, period or apparent plausibility.
- For all valid paired observations report Pearson sample correlation,
  sign agreement using mathematical sign (-1, 0, +1), each source's mean
  monthly percent and 12 times that mean, and mean OpenSourceAP minus French
  spread in percentage points. Undefined correlations remain UNKNOWN; no
  inference from 1 or a constant series. Report observed/expected counts.
- Save all 252 month-level pairs including missing reasons, plus the 10
  largest absolute monthly differences sorted by magnitude then YYYY-MM.
  This selection locates discrepancies only; it is not a separate trading
  strategy, cause attribution or favorable performance window.
- Save machine-readable receipt and report, with prespecified formula and
  limitations. Offline reruns verify pinned input/protocol hashes before
  calculations. Preserve failed and unknown observations.

## Interpretation

Common return units and month boundaries enable descriptive comparison, not
like-for-like performance ranking. Both are public long-short aggregate
series, may use overlapping CRSP source data, and were published after the
sample dates. Neither is independent source-level replication of the other.
The project candidate is a different long-only 252/21 trading-bar ranking;
no account, economic promotion, paper or production status follows from these
descriptive statistics.
