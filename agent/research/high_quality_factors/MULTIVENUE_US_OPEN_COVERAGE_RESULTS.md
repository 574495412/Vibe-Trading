# Multi-venue US-equity reference: 2005 open-gap coverage

**NOT_ADMITTED.** No signals, returns or account results were computed. The
publisher's [dataset card](https://huggingface.co/datasets/billyyiu747/multi-venue-market-history)
labels the dataset CC BY-NC-SA 4.0; that label is not proof of the publisher's
rights in every underlying market feed. The card does not identify a
permanent security master or establish its US-equity source, intraday
publication, adjustment history, full delisting coverage or legal permission
for other datasets. Its 801 labels are not the frozen all-US universe.

After fixing [the coverage protocol](MULTIVENUE_US_OPEN_COVERAGE_PROTOCOL.md),
we downloaded `pre-core/us_equities_daily_ohlcv_20000103_20260925.parquet`
at pinned revision `7291a396b02d3807e86a54436eba10da63ad813e` into the
Git-ignored `data/multivenue_7291a3/`. The local file is 90,487,547 bytes,
4,245,071 rows in five row groups, SHA-256
`e0e09c9a47699f77f310b1318998d4a00e6b3693538a06c05ff82aa50ade3c20`,
matching the repository's published large-file metadata. Its columns are
`ticker`, `date`, `open`, `high`, `low`, `close`, `volume`, `adjclose_yh`
and `split_factor`. The hash pins bytes; it does not establish true source,
ownership, history or accuracy.

The [receipt](MULTIVENUE_US_OPEN_COVERAGE_RECEIPT.json) uses exactly the
previously documented **1,579 label × next-session-date pairs** for which
the original Johnbrick file lacked a positive opening price. For this source,
all **1,579 pairs had no exact text-and-date row**; there were zero exact
positive matches and zero duplicate or invalid exact matches. A separate
full-frame Pandas merge reproduced the zero; the 1,579 pairs use 155 distinct
target ticker strings and none appeared anywhere as an exact ticker string
in the 4,245,071-row file. As a positive filter control, the file has 531
rows on 2005-02-01, including an `AAPL` opening row. These are text labels,
not verified security counts. Absence is not proof that a security did not
trade: sources may use renamed, recycled or suffixed symbols. No labels were
normalized, no source bars were inserted into the factor, and no price
comparisons or economic outcomes were calculated. This diagnostic read the
pinned prior receipt's recorded target labels and dates; it did not reread or
independently reconstruct the underlying original membership or price data.

To reproduce with the pinned file in place and the research environment:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.multivenue_us_2005_coverage > /tmp/multivenue_2005_receipt.json
cmp /tmp/multivenue_2005_receipt.json agent/research/high_quality_factors/MULTIVENUE_US_OPEN_COVERAGE_RECEIPT.json
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest agent/research/high_quality_factors/test_multivenue_us_2005_coverage.py -q --import-mode=importlib
```

The strict comparison does not establish anything about ticker identity,
market-wide coverage, execution, historic data vintages, economic quality or
permission to distribute underlying price rows. Results remain UNKNOWN.
