# 2005 next-open source-label coverage supplement

**Status: NOT_ADMITTED; no factor or account result.** Twelve pinned public
minute-data shards were downloaded and locally checked against their resolver
SHA-256 and sizes. On this exact-label data-only comparison, they provide only
one positive unique 09:30 candidate for the 1,579 source-label/month pairs
whose daily next-open value is absent or invalid. A candidate is not a
verified identity, opening auction price, fill or usable account input.

## Inputs and fixed method

The [protocol](HF_2005_OPEN_SUPPLEMENT_PROTOCOL.md) was fixed before these
12 shards were inspected. The [manifest](HF_2005_OPEN_MANIFEST.json) fixes
the 12 URLs, expected sizes and resolver-reported hashes at Hugging Face
revision `ef1551b11d8ee3e35c7521cf36deee155b43e77d`. Local bytes were
downloaded and verified both before and after analysis; the 2,898,796,267
bytes remain under the Git-ignored research `data/` directory. The
[receipt](HF_2005_OPEN_SUPPLEMENT_RECEIPT.json) contains every label, source
category, date, observed open, hash and data-only boundary. The original
S&P source membership and price files and no-trade labels were also hash
verified. `exchange_calendars==4.13.2` supplied the 12 scheduled XNYS opens.

The dataset publisher states that minute bars originate from Finnhub. The
uploader's rights and redistribution terms, price adjustment conventions,
historical vintage, permanent identifiers and full-delisting coverage remain
unverified. No source identifies a security merely by this label join; the
S&P package can retrospectively rename or suffix labels. A minute bar at
09:30 is a source observation, not proof of an actual open, traded quantity
available to an order, auction fill, or contemporary data availability.

## Results

Each row has the 500 exact source labels active at the signal date. `Daily
missing` includes both a present row with missing open and a missing row.
`Minute valid` means exactly one 09:30 row with finite positive open and
volume; it is not an execution rate. `Both gap and minute valid` counts
exact text matches only among the retrospective daily gaps, and is never used
to choose signal-time members.

| Signal | Next session | Labels | Daily positive open | Daily missing | Unique positive minute | Both gap and minute valid |
|---|---|---:|---:|---:|---:|---:|
| 2005-01-31 | 2005-02-01 | 500 | 364 | 136 | 136 | 0 |
| 2005-02-28 | 2005-03-01 | 500 | 362 | 138 | 157 | 0 |
| 2005-03-31 | 2005-04-01 | 500 | 366 | 134 | 128 | 0 |
| 2005-04-29 | 2005-05-02 | 500 | 366 | 134 | 138 | 0 |
| 2005-05-31 | 2005-06-01 | 500 | 350 | 150 | 167 | 1 |
| 2005-06-30 | 2005-07-01 | 500 | 366 | 134 | 150 | 0 |
| 2005-07-29 | 2005-08-01 | 500 | 369 | 131 | 165 | 0 |
| 2005-08-31 | 2005-09-01 | 500 | 372 | 128 | 146 | 0 |
| 2005-09-30 | 2005-10-03 | 500 | 373 | 127 | 169 | 0 |
| 2005-10-31 | 2005-11-01 | 500 | 376 | 124 | 146 | 0 |
| 2005-11-30 | 2005-12-01 | 500 | 377 | 123 | 134 | 0 |
| 2005-12-30 | 2006-01-03 | 500 | 380 | 120 | 175 | 0 |
| **Total** | | **6,000** | **4,421** | **1,579** | **1,811** | **1** |

The full cross-tab shows 1,575 present daily rows with missing opens and no
exact-label 09:30 bar, three absent daily rows with no exact-label 09:30 bar,
and one missing-open daily row with a unique positive minute bar. Of the
4,421 positive daily rows, 1,810 have a unique positive minute bar and 2,611
have no exact-label 09:30 bar. No duplicate 09:30 or invalid 09:30 bar
occurred among these labels and dates. These counts do not distinguish a
truly absent bar from a label convention/identity mismatch or source scope.

The sole gap-plus-minute record is text label `AVP`, signal 2005-05-31 and
next session 2005-06-01. Its daily-source row has missing open and source
`crsp-patch`; the minute source has one 09:30 bar with open 39.79 and
positive volume. This is a data lead, not an established identity match or
an executable replacement. None of the 6,000 source-label/next-session pairs
was flagged by the downloaded no-trade file; that file is not known to be
complete and its silence does not establish tradability.

The audit leaves the original account and S&P signal diagnostic UNKNOWN:
these data do not resolve the required historical security identity,
vendor vintages, corporate actions, settlement, delisting or liquidity, and
they are not spliced into any signal or account. Other dates and instruments
may have different coverage.

## Reproduce

From the repository root with `requests`, pandas, NumPy, PyArrow, and
`exchange_calendars==4.13.2`, the original hash-fixed S&P files, and the
retained manifest:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/hf_2005_download.py --download
PYTHONPATH=agent python agent/research/high_quality_factors/hf_2005_open_supplement.py /tmp/hf-2005-supplement.json
cmp /tmp/hf-2005-supplement.json agent/research/high_quality_factors/HF_2005_OPEN_SUPPLEMENT_RECEIPT.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_hf_2005_open_supplement.py -q --import-mode=importlib
```

Download and audit commands verify file hashes; hash agreement proves byte
identity, not rights, vendor accuracy, data completeness or historical
availability. A missing or corrupt shard is recorded as `shard_unavailable`
and cannot be mistaken for an absent minute bar.
