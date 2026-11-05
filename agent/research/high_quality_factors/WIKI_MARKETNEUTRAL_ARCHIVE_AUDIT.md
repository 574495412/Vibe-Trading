# Quandl WIKI prices: downloaded mirror and limited coverage

**NOT_ADMITTED; no factor signal, strategy return or account result.** On
2026-11-03 Asia/Shanghai, we downloaded the public Kaggle mirror
[`marketneutral/quandl-wiki-prices-us-equites`](https://www.kaggle.com/datasets/marketneutral/quandl-wiki-prices-us-equites)
without logging in, from its documented API endpoint
`https://www.kaggle.com/api/v1/datasets/download/marketneutral/quandl-wiki-prices-us-equites`.
The original [Nasdaq Data Link WIKI/PRICES page](https://data.nasdaq.com/databases/WIKIP)
describes its OHLC, dividend and split data as public domain. The mirror's
metadata identifies its contents as that Quandl WIKI data, but its Kaggle
`licenseName` is `Unknown`. We did not authenticate the mirror against a
publisher-signed original, prove the absence of third-party alterations, or
assume that other underlying sources in the project are public domain. The
official publisher states that this discontinued feed is no longer recommended
for investment or analysis.

The archive is local under the Git-ignored
`data/wiki_marketneutral_20261103/wiki_archive.zip` and is **463,184,323**
bytes, SHA-256
`adfd226694c6f3ec2c56b585d973764180a39a3ec516601721e90096dc1de94f`.
It has one `WIKI_PRICES.csv` member of 1,797,003,576 uncompressed bytes;
the member was read completely and its ZIP CRC verified. This hash only pins
the downloaded mirror, not original publisher authenticity or rights in a
different dataset.

## Observed data, not admission

The stream inventory found **15,389,314 rows and 3,199 distinct ticker
strings**, dated 1962-01-02 through 2018-03-27. Fields include ticker, date,
open/high/low/close, volume, ex-dividend, split ratio and adjusted OHLCV. In
2005 the file contains 556,075 rows and 2,268 distinct ticker strings, all
with a finite positive `open` in the file. These are file observations,
not a security count, a listing universe, confirmed historical auction
prices, or evidence that the prices were known at a particular past time.
The 2018 file contains no 2018-04-01 onward data and **no 2022–2025 OOS
prices**. A copy of this dataset cannot establish delisting coverage,
stable identity, corporate-action completeness, event payment availability,
revision vintages or transaction fills.

The [inventory receipt](WIKI_MARKETNEUTRAL_INVENTORY_RECEIPT.json) reports
annual row, label and field counts. No row-level source data is embedded in
the receipt; the complete archive remains ignored by Git.

## Retrospective comparison with previously observed 2005 open gaps

After downloading and inspecting this source, we compared its exact
`(ticker, date)` labels against the **previously recorded** 1,579 next-open
gap label/date pairs in [the 2005 supplement receipt](HF_2005_OPEN_SUPPLEMENT_RECEIPT.json),
whose SHA-256 is
`a739458a6066f50cefd08bed8e30d4f34da271e411b277a196af1c94564e4c3b`.
This is an exploratory, retrospective source-coverage check, **not** a
preregistered hypothesis or strategy result. We used exact text only: no
suffix removal, inferred historical rename, price substitution or identity
mapping. Of 1,579 label/date pairs, **2** have one matching row with a finite
positive WIKI `open`; **1,577** have no exact row. No target had a duplicate
or non-positive match. The [receipt](WIKI_MARKETNEUTRAL_2005_GAP_RECEIPT.json)
retains the per-session counts.

No exact row is not proof that the corresponding company had no price: the
prior source may use a retrospective ticker or suffix. Conversely, a text
match is not proof of a particular security, executable opening price or
permitted account fill. Johnbrick's existing data also incorporates WIKI;
this mirror is therefore not assumed to be an independent corroborating
feed. None of these rows were spliced into the frozen factor or account.

## Reproduce locally

With the pinned ZIP retained and pandas, NumPy and PyArrow installed:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.wiki_marketneutral_inventory \
  agent/research/high_quality_factors/data/wiki_marketneutral_20261103/wiki_archive.zip \
  > /tmp/wiki_inventory.json
cmp /tmp/wiki_inventory.json agent/research/high_quality_factors/WIKI_MARKETNEUTRAL_INVENTORY_RECEIPT.json

PYTHONPATH=agent python -m research.high_quality_factors.wiki_marketneutral_2005_gap_check \
  agent/research/high_quality_factors/data/wiki_marketneutral_20261103/wiki_archive.zip \
  agent/research/high_quality_factors/HF_2005_OPEN_SUPPLEMENT_RECEIPT.json \
  > /tmp/wiki_gap_check.json
cmp /tmp/wiki_gap_check.json agent/research/high_quality_factors/WIKI_MARKETNEUTRAL_2005_GAP_RECEIPT.json
```

Both scripts hash the archive before and after their full streaming read; the
gap comparison also pins the pre-existing receipt. The economic gate remains
**UNKNOWN**.
