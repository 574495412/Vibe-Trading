# Cross-source S&P 500 membership audit

This is a data comparison, not a factor test, not a correction to either
dataset, and not proof of point-in-time membership or permanent security
identity. The separately maintained projects may share Wikipedia and other
upstream sources, so agreement is not statistically independent verification
or proof of correctness. No strategy economics were inspected.

## Fixed inputs

* [lawcal/sp500-components-history](https://github.com/lawcal/sp500-components-history/tree/bb43682b4078a6266bc1ad157f3e1ec8b12af31f),
  pinned commit `bb43682b4078a6266bc1ad157f3e1ec8b12af31f`; the local
  `components_history.csv` SHA-256 is
  `d85a60de644fa6e0a8bb53cf6fd98c65a6928c13d34d3b4e207f818baed74855`.
  The 1,005 rows provide symbol, issuer CIK, effective-date fields and a
  `created_at` date. The repository lists the MIT license; its underlying
  Wikipedia and manually backfilled data remain subject to source terms.
* The previously downloaded Johnbrick S&P 500 `membership_intervals.parquet`,
  SHA-256 `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
  See [its separate receipt](SP500_ROLLING_DATA_AUDIT_20261031.md) for the
  mutable release, independent file hashes and unresolved data license.

Both sources describe their effective intervals as inclusive start and
exclusive end. Lawcal entries are additionally filtered to `created_at` on
or before each comparison date, following its source implementation. A `*`
marks an approximate effective date and is retained as an uncertainty count.
This filter does **not** establish when each field, including manually
backfilled CIK, was actually known. Lawcal's own history starts 2007-03-05;
it cannot validate the frozen experiment's 2004–2006 warm-up/training data.

The two sets are first compared by their exact source labels. A separate
dot-to-dash comparison is a spelling diagnostic only: it neither resolves
share classes nor maps suffixed labels such as `AAL-199702` to another ticker.
The script reports duplicate active labels and normalization collisions;
unmatched labels remain unmatched and are not dropped from the receipt.

## Results

| Date | Johnbrick labels | Lawcal symbols | Exact intersection | Exact only Johnbrick | Exact only lawcal | Lawcal effective but created later | Lawcal active with approximate boundary |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010-12-31 | 500 | 488 | 346 | 154 | 142 | 48 | 142 |
| 2015-12-31 | 504 | 498 | 410 | 94 | 88 | 38 | 63 |
| 2020-12-31 | 505 | 505 | 482 | 23 | 23 | 19 | 19 |
| 2022-12-30 | 503 | 503 | 491 | 12 | 12 | 12 | 13 |
| 2025-12-31 | 503 | 501 | 495 | 8 | 6 | 6 | 10 |

The mismatches can include ticker aliases, source-specific suffixes, differing
revision/effective dates or actual inconsistencies; these counts alone do not
identify which source is correct. On 2025-12-31 the dot/dash-only comparison
raises the intersection from 495 to 497, illustrating a limited formatting
effect rather than full reconciliation. CIK is an issuer identifier: on that
date, three CIKs occur more than once among matched rows. It cannot by itself
distinguish all security classes or prove continuous historical identity.
For example, 97 of the 154 Johnbrick-only labels in 2010 have a `-YYYYMM`
suffix; stripping it might hide distinct securities and is not performed.

The full machine-readable receipt, including every unmatched label at these
five dates, is retained locally at
`data/lawcal_sp500_bb43682b/cross_source_membership_receipt.json`, SHA-256
`ae2e4c8e3cf52e38cfeac28db8691276db3434da680559bd684e2f81c14d1867`.
The source-data directory is Git-ignored while its redistribution rights are
unresolved. A successful checksum proves byte identity, not data correctness.

## Reproduce

With the two pinned inputs and pandas/pyarrow installed:

```sh
python agent/research/high_quality_factors/cross_source_membership_audit.py \
  --output /tmp/cross_source_membership_receipt.json
```

The script verifies both SHA-256 digests before comparison and fails on
malformed source date tokens. Before any diagnostic based on this dataset,
the unresolved label history, security identity, adjustment vintage and
point-in-time availability still need independent evidence. This comparison
does not change the frozen diagnostic or account admission criteria.
