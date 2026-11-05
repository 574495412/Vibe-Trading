# DoltHub historical opens: exact-label gaps and post-hoc suffix leads

**Status: NOT_ADMITTED.** The checks below found source-price leads but did
not prove historical security identity, point-in-time availability, original
price basis, cash distributions, delisting proceeds, liquidity or executable
fills. Nothing was inserted into the frozen factor or account.

## Source and sample

The public [DoltHub stock database](https://www.dolthub.com/repositories/post-no-preference/stocks)
exposes read-only SQL without an account through its
[documented API](https://www.dolthub.com/docs/products/dolthub/api/v1alpha1/sql/).
The source snapshot was fixed by `SELECT HASHOF('HEAD')` to Dolt commit
`7r5hhqcc65mufo48tlpr29bbts05pu3m`; all row queries explicitly use `AS OF`
that hash. The selected `ohlcv` table is keyed by `(date, act_symbol)` and a
query at that revision returns its earliest row on **2011-01-03**. Therefore
it cannot fill the 2004 warmup or 2005–2010 signals. `dividend` provides
symbol, ex-date and amount, with no payment date in its schema; `split`
provides symbol, ex-date and ratio fields. The `symbol` table is keyed by a
label, not a permanent security ID. The original provider and usage rights
of the underlying market observations, adjustment conventions and source
publication vintages are not independently established here. Other websites
describe this dataset as CC BY-SA 4.0, but we did not establish that claim
from the publisher's own terms or infer a license for every upstream input.

The fixed [S&P preflight](SP500_ADMISSION_PREFLIGHT_20261031.md) yields **426**
missing or invalid next-open label/session pairs for 2011–2025. This number
uses the complete active label set at each signal close; it is not restricted
by whether Dolt has a later value. The [exact-label protocol](DOLTHUB_OPEN_GAPS_PROTOCOL.md)
was frozen before the 426 matching results, and all 77 date-specific SQL
queries completed successfully. The [receipt](DOLTHUB_OPEN_GAPS_RECEIPT.json)
retains each original gap, query response hashes and category.

| Exact-label result | Source-label/next-session pairs |
| --- | ---: |
| Original S&P daily open absent or invalid | 426 |
| Matching Dolt row with positive finite open | 0 |
| No exact same-label Dolt row | 426 |
| Query unavailable, invalid price or duplicate | 0 |

An absent exact label does **not** prove the security lacks prices: source
labels may be retrospectively renamed or contain artificial suffixes.

## Separate post-hoc suffix-removal investigation

After seeing the exact-label result we noticed **422 of the 426** gaps had a
`-YYYYMM` suffix. We then froze the separate
[suffix-lead protocol](DOLTHUB_SUFFIX_LEADS_PROTOCOL.md) before issuing those
74 distinct-date queries. This change is explicitly post-hoc and is for
locating possible source observations, not constructing an investable sample.
It strips only a trailing ASCII six-digit suffix and records the original
label, bare queried label and same-day active-label collisions in the
[second receipt](DOLTHUB_SUFFIX_LEADS_RECEIPT.json). The other four gaps are
outside this suffix investigation and remain in the original 426 count.

| Suffix-only result | Label/session pairs |
| --- | ---: |
| Eligible suffixed subset of the original gaps | 422 |
| Bare-label row with positive finite open | 114 |
| Bare label has no row | 308 |
| Query unavailable or invalid open | 0 |
| Of the 114, another active source label has the same bare form | 68 |
| Of the 114, no other active source label shares that form | 46 |

The 114 positive rows correspond to only four source labels; 68 are
`JCI-201609` observations where `JCI` is also an active source label, for
example on 2011-01-31. A same-day bare-label collision is a warning, not a
determination that two identifiers denote the same or different securities.
Absence of that particular collision among 46 rows is likewise not identity
verification: ticker reuse outside the active source set, share classes,
vendor backfills and data semantics remain unresolved. We neither splice the
46 nor any of the 68 into the account.

## Concrete label hazard

At the fixed commit, a Dolt `ohlcv` query for 2022-03-31 returns an `FB` row,
whereas the same snapshot's current `symbol` row calls `FB` “ProShares S&P 500
Dynamic Buffer ETF” and marks it as an ETF. [Meta's contemporaneous issuer
announcement](https://investor.atmeta.com/investor-news/press-release-details/2022/Meta-Platforms-Inc.-to-Change-Ticker-Symbol-to-META-on-June-9/default.aspx)
says Meta's Class A stock used `FB` until the 2022-06-09 change. Joining a
current `symbol` row to a historical bar by ticker would therefore confuse
time-varying identities; the case does not validate any particular gap.
Separately the fixed snapshot has a `TWTR` bar dated 2022-10-27 while its
current `symbol.last_seen` field is 2022-10-23, so the latter is not a
verified last-trade date. The seven targeted API responses for these examples,
earliest date, AAPL dividend and AAPL split are preserved in ignored
`data/dolthub_open_gaps_7r5hhq/reference_cases.json`, SHA-256
`a51b37b44af52f09e1f7bf343637fc846eeeb95c0947d6bb221bbd9c9b7ab41d`.

## Reproduce and limits

The exact and suffix receipts bind the fixed revision, query text, per-date
cached response SHA-256, source inputs, script and protocol hashes. The
source responses, including source prices, remain under the Git-ignored
`data/dolthub_open_gaps_7r5hhq/` and `data/dolthub_suffix_leads_7r5hhq/`
directories. The suffix receipt records classifications rather than raw
prices. Rerun offline with the retained caches and fixed original inputs:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/dolthub_open_gaps.py --output /tmp/dolt-exact.json
cmp /tmp/dolt-exact.json agent/research/high_quality_factors/DOLTHUB_OPEN_GAPS_RECEIPT.json
PYTHONPATH=agent python agent/research/high_quality_factors/dolthub_suffix_leads.py --output /tmp/dolt-suffix.json
cmp /tmp/dolt-suffix.json agent/research/high_quality_factors/DOLTHUB_SUFFIX_LEADS_RECEIPT.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_dolthub_open_gaps.py agent/research/high_quality_factors/test_dolthub_suffix_leads.py -q --import-mode=importlib
```

Both scripts require pandas, NumPy, PyArrow, `requests` and
`exchange_calendars==4.13.2`. `--fetch` requests missing or previously failed
per-date responses; absence of a cache remains `query_unavailable`, not a
negative match. A Dolt commit and byte hashes fix query outputs for this
check, but are not historical knowledge timestamps or independent source
authentication.
