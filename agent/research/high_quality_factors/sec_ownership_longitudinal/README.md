# 2006–2025 historical issuer-observation coverage

**Status: issuer observations only; the S&P factor diagnostic remains
UNKNOWN and the source is not admitted.** This is not a return, IC or
portfolio calculation. The frozen [data-only protocol](PROTOCOL.md) fixes
the window, normalization and classification before the counts below were
computed. The [receipt](receipt.json) retains the 240 month-end dates,
yearly denominators, unmatched and multi-CIK labels, 20 file hashes, software
versions and the month-end calendar hash.

We downloaded the public [SEC ownership dataset](https://huggingface.co/datasets/austin-starks/sec-ownership-disclosures)
at revision `a9c886a49b957fa9a8d2382985a13d123c2c2757`, all 20
`insider_filings` annual Parquet files (2006–2025), and its snapshot manifest.
The publisher labels its dataset MIT and derives it from quarterly SEC
Forms 3/4/5. All local bytes match the snapshot manifest; the manifest itself
has SHA-256 `b21f03ff5e346ab1a7a6fe4ca6910de9e9fd1aec23a69439eab4cee7f2547095`.
This establishes local bytes, not independent SEC authenticity or historical
vintage. Raw files remain in Git-ignored `../data/sec_ownership_snapshot_a9c886a/`.

For each active vendor membership label at a month end, we inspect **only**
filings dated in `[signal_date - 12 calendar months, signal_date)`. Enclosing
ASCII quote pairs and surrounding whitespace are stripped from the *filed*
ticker; unmatched outer quotes are retained. There is no fuzzy match, return lookup, class selection or inference from the
publisher's separate `resolvedTicker`. Multiple observations of a single CIK
count as one issuer. Missing observations remain unknown. The first 12 months
have incomplete lookback because the source starts in 2006; the frozen 2005
signal period and 2004 warm-up cannot be audited from these files.

| Year | Label × month denominator | One CIK | Multiple CIK | No exact match | Incomplete lookback months |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2006 | 6,000 | 3,383 (56.38%) | 67 (1.12%) | 2,550 (42.50%) | 12 |
| 2007 | 6,000 | 3,677 (61.28%) | 51 (0.85%) | 2,272 (37.87%) | 0 |
| 2008 | 5,999 | 3,910 (65.18%) | 60 (1.00%) | 2,029 (33.82%) | 0 |
| 2009 | 6,000 | 4,120 (68.67%) | 43 (0.72%) | 1,837 (30.62%) | 0 |
| 2010 | 6,000 | 4,174 (69.57%) | 54 (0.90%) | 1,772 (29.53%) | 0 |
| 2011 | 6,000 | 4,282 (71.37%) | 79 (1.32%) | 1,639 (27.32%) | 0 |
| 2012 | 6,000 | 4,477 (74.62%) | 44 (0.73%) | 1,479 (24.65%) | 0 |
| 2013 | 6,000 | 4,600 (76.67%) | 25 (0.42%) | 1,375 (22.92%) | 0 |
| 2014 | 6,014 | 4,661 (77.50%) | 29 (0.48%) | 1,324 (22.02%) | 0 |
| 2015 | 6,036 | 4,826 (79.95%) | 30 (0.50%) | 1,180 (19.55%) | 0 |
| 2016 | 6,057 | 5,038 (83.18%) | 84 (1.39%) | 935 (15.44%) | 0 |
| 2017 | 6,060 | 5,207 (85.92%) | 78 (1.29%) | 775 (12.79%) | 0 |
| 2018 | 6,060 | 5,413 (89.32%) | 63 (1.04%) | 584 (9.64%) | 0 |
| 2019 | 6,060 | 5,545 (91.50%) | 92 (1.52%) | 423 (6.98%) | 0 |
| 2020 | 6,060 | 5,693 (93.94%) | 44 (0.73%) | 323 (5.33%) | 0 |
| 2021 | 6,060 | 5,746 (94.82%) | 32 (0.53%) | 282 (4.65%) | 0 |
| 2022 | 6,044 | 5,751 (95.15%) | 48 (0.79%) | 245 (4.05%) | 0 |
| 2023 | 6,036 | 5,838 (96.72%) | 28 (0.46%) | 170 (2.82%) | 0 |
| 2024 | 6,037 | 5,865 (97.15%) | 47 (0.78%) | 125 (2.07%) | 0 |
| 2025 | 6,036 | 5,890 (97.58%) | 24 (0.40%) | 122 (2.02%) | 0 |
| Total | 120,559 | 98,096 (81.37%) | 1,022 (0.85%) | 21,441 (17.78%) | 12 |

Percentages use each row's label-month denominator, and round independently.
The data demonstrate the need to retain conflicts and missingness: they do
not establish why historical coverage changes. One observed CIK is an issuer
clue, not proof of a unique security/share class, a continuously valid mapping,
an adjusted-price series, index membership, tradability or delisting proceeds.
The result cannot be used as the frozen candidate's membership/identity mask.

The initial version removed any leading or trailing quote characters even if
they were not paired. The input contains 22 rows (2006–2008) with unmatched
outer quotes after removing matching pairs. The corrected implementation
retains the unmatched characters and records their annual counts. The full
month records and all annual classifications are unchanged after rerunning.
The earlier receipt, source and protocol remain under `*_before_quote_correction.*`;
their hashes still match the prior receipt. This was a data-cleaning correction,
not a candidate, window or performance change.

All 4,700,300 observed filing-owner rows report
`availabilitySource=sec_dataset_filing_date`; the Parquet `availableAt` field
has no timezone metadata. Interpreting its encoded values as UTC, each agrees
with New York 23:59:59.999 on its filing date (zero mismatches). This agrees
with the publisher's pinned source
[`form345Dataset.ts`](https://github.com/austin-starks/sec-ownership-disclosures/blob/aaa6e7a8d8a00d22d221e288d9f2f3e0a6150625/src/extraction/form345Dataset.ts)
and [`disclosureDates.ts`](https://github.com/austin-starks/sec-ownership-disclosures/blob/aaa6e7a8d8a00d22d221e288d9f2f3e0a6150625/src/utils/disclosureDates.ts).
It is an inferred conservative date boundary, **not** an SEC acceptance
timestamp, or evidence the currently revised extract was available then.
Annual files are partitioned by UTC `availableAt`, not the filing date's
calendar year: e.g. the 2008 file includes 701 filings dated 2007-12-31.
The audit reads adjacent partitions to preserve such rows.

For a same-source sanity check, the previously retained 2022Q1 ZIP has SHA-256
`bc733530b3360ec59b624041043a4b50619feba4cd8a13aea441d171d6d2c2c5`, the
same hash embedded in the 2022 Parquet rows' `rawArchiveKey`. Restricting both
to 2022Q1 filings strictly before March 31 gives identical CIK sets for all
505 active labels in the prior single-quarter receipt (0 discrepancies).
Because both derive from the same source ZIP, this is not an independent
cross-source verification; the ZIP itself has not been checked against SEC.

## Reproduce

From the repository root with the research environment, pandas, PyArrow and
`exchange_calendars==4.13.2`, and the existing hash-fixed S&P membership file:

```sh
python agent/research/high_quality_factors/sec_ownership_longitudinal/download.py
PYTHONPATH=agent python agent/research/high_quality_factors/sec_ownership_longitudinal/audit.py /tmp/sec-ownership-longitudinal.json
cmp /tmp/sec-ownership-longitudinal.json agent/research/high_quality_factors/sec_ownership_longitudinal/receipt.json
PYTHONPATH=agent python agent/research/high_quality_factors/sec_ownership_longitudinal/crosscheck_2022q1.py
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/sec_ownership_longitudinal/test_normalize_symbols.py -q
```

The recorded receipt contains Python and library versions; use the same
environment to compare bytes. The program verifies all 20 files and the
membership input both before and after processing. The reproducibility check
does not validate the publisher's upstream inputs or fill missing evidence.
