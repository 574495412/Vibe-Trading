# Johnbrick CRSP cross-check: source-code and denominator audit

Status: **SOURCE_REVIEW_ONLY; NOT_ADMITTED**. Checked 2026-11-03. This is a
review of the publisher's program and claims, not an independent run, a
security-master mapping, or a factor or account result. No Kaggle CRSP data
or price/return observations were downloaded for this review.

## Pinned inputs

The GitHub `main` reference resolved on inspection to commit
`6738888cc01c5f78aba3a5fe24e85d8446ea0b19`. The pinned
[`tools/full_crsp_check.py`](https://github.com/Johnbrick123/sp500-data/blob/6738888cc01c5f78aba3a5fe24e85d8446ea0b19/tools/full_crsp_check.py)
has SHA-256 `c79dadfd14e8dc20bdbac90cfdd8d574be9898404358c26cd1cf1ea49d1aee69`;
the pinned [README](https://github.com/Johnbrick123/sp500-data/blob/6738888cc01c5f78aba3a5fe24e85d8446ea0b19/README.md)
has SHA-256 `2650e119b7e3fa4f9756d1a5995aada5e8b7628177d5d98b7a039aca5fa6e2e2`.
These hashes bind source bytes, not the particular data, configuration or
executable environment that generated the publisher's reported results.
The present analysis is not evidence that this commit produced our separately
downloaded 2026-10-31 snapshot.

The pinned README reports 6,943,082 compared member-days, 669 beyond 0.5
percentage points, and 99.990% within tolerance, through 2024. Those are
publisher statements; their underlying run and inputs have not been verified
here. The README says 2025 and 2026 are outside that CRSP comparison. The
script takes the first `kag/**/*.csv` it finds; its schema references PERMNO,
date, price, return and shares outstanding. The publisher's separate pinned
[`probe_crsp.py`](https://github.com/Johnbrick123/sp500-data/blob/6738888cc01c5f78aba3a5fe24e85d8446ea0b19/probe_crsp.py)
describes it as a Kaggle CRSP dump. The uploader's data redistribution rights
and our right to use the CRSP data are not established by this code or by
public access.

## How the mapping and comparison are formed

* For post-1995 labels, the code constructs candidate PERMNO sets from the
  first available annual rows, including the top 3,000 by market capitalization,
  qualifying later listings and previously known PERMNOs. It then derives the
  publisher series' daily returns from adjusted closes and restricts them to
  that label's purported index-membership days.
* The `best` routine uses a label's returns over the **whole year** to rank
  available candidate-return correlations, then chooses among up to eight
  leading correlations using the proportion of returns close to the publisher
  series. A monthly map normally inherits this full-year match; it may be
  replaced using same-month return correlations and match thresholds. Thus a
  mapping for an earlier date can depend on later returns from the same year
  or month. It is a retrospective fit for this comparison, not evidence of
  what security identity was known on the earlier date. For pre-1996 labels
  present in the separately supplied `pre1996/membership.csv`, the code uses
  its supplied PERMNO instead; other labels can still proceed to the fitting
  path.
* The script compares days only after constructing maps. In an unmapped month
  it may use a previous month's return series and fill gaps from the next
  month's; months for which neither is available are skipped. The printed
  percentage uses `both = x.dropna(subset=['ours', 'ret'])` as its denominator.
  Its additional missing-return counts are calculated from `x`, after any
  earlier skips. Therefore the denominator establishes the number of paired
  observations in that run, not that every historical index member, exchange
  security or relevant account observation was successfully verified.
* The script flags differences greater than `TOL`, default 0.5 percentage
  points. It also reports label-year sums of daily differences; source comments
  describe using some of those differences as input for dividend overrides.
  This code review does not reconstruct any later overrides or quantify their
  effect. A check whose mapping is fitted on the same return observations is
  useful for finding leads, but is not an independent identity certification
  or an untouched out-of-sample test.

The program checks daily return agreement, not the frozen account's raw
next-open fills, permanent security IDs, all-US stock universe, cash payment
availability or vintage-by-vintage publication times. The inferred price
mapping and aggregate percentage must not be promoted into any of those
claims. No economic gate was evaluated or altered.

## Recheck source bytes

```sh
curl -fsSL 'https://raw.githubusercontent.com/Johnbrick123/sp500-data/6738888cc01c5f78aba3a5fe24e85d8446ea0b19/tools/full_crsp_check.py' | shasum -a 256
curl -fsSL 'https://raw.githubusercontent.com/Johnbrick123/sp500-data/6738888cc01c5f78aba3a5fe24e85d8446ea0b19/README.md' | shasum -a 256
```
