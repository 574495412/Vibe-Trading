# Aethereal retrospective next-open coverage: 2022–2025

**NOT_ADMITTED.** On 2026-11-03 we downloaded the current
[Aethereal S&P 500 stock price file](https://dataset.aethereal.top/datasets/sp500-stock-prices)
without an account, for the source's stated research/education use. The
provider explicitly says it covers **current** constituents only, creating
survivorship bias. Its site does not establish a vendor-independent original,
the as-of vintage of the bars, historical security identities, or executable
opening prices. The 44,560,362-byte Parquet file and original Johnbrick
files are kept under Git-ignored `data/`; their pinned hashes and the rules
are in [the protocol](AETHEREAL_OOS_OPEN_PROTOCOL.md).

The independently regenerated [receipt](AETHEREAL_OOS_OPEN_RECEIPT.json)
contains the complete counts. The target denominator is historical
**label × next-session-date pairs** in Johnbrick's index intervals, not
individual verified securities, account holdings, trades or all US stocks.

| Decision year | Target label-date pairs | Aethereal valid open | Aethereal no exact row | Both valid and within fixed tolerance |
| --- | ---: | ---: | ---: | ---: |
| 2022 | 6,044 | 5,149 | 895 | 5,149 |
| 2023 | 6,036 | 5,325 | 711 | 5,325 |
| 2024 | 6,037 | 5,495 | 542 | 5,495 |
| 2025 | 6,036 | 5,677 | 359 | 5,677 |
| **Total** | **24,153** | **21,646** | **2,507** | **21,646** |

Johnbrick has 24,149 unique positive-open pairs and four missing pairs. All
21,646 pairs valid on both sides compare within the prespecified one-cent/
relative tolerance, and every corresponding Johnbrick row is labeled
`yahoo`. This is a conditional numerical comparison, **not evidence that the
two suppliers are independent or that the labels represent the same security**.
The tolerance does not prove the actual executable open, and an absent exact
label is not proof that no security or price existed. The current-constituent
sample and this retrospective lookup cannot establish data availability at
the historical decision time, delisting coverage, event settlements or the
frozen exchange-wide common-stock universe.

## Preserved implementation mistake

The first execution incorrectly used `end > decision` without treating
`end=NaT` as open-ended. It therefore excluded 503 open-ended membership
records and produced a **wrong 2,440-pair denominator** (29 Aethereal valid
pairs, 2,411 missing) rather than the correct 24,153. This was a data parsing
error, not an economic result; those first counts are invalid and must not be
used. The protocol above was clarified after observing the implementation
mistake, the code was fixed to apply open-ended `[start,end)` semantics, and
the result was regenerated. The sample-based unit test explicitly checks NaT,
the exclusive end boundary, duplicate membership and ambiguous price rows.
No factor signal, account performance, price substitution or threshold tuning
was performed.

## Reproduce

Using the pinned local data and the environment described in the main
research README:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.aethereal_oos_open_diagnostic \
  > /tmp/aethereal_oos_open.json
cmp /tmp/aethereal_oos_open.json agent/research/high_quality_factors/AETHEREAL_OOS_OPEN_RECEIPT.json
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest \
  agent/research/high_quality_factors/test_aethereal_oos_open_diagnostic.py -q --import-mode=importlib
```

The source hashes are checked both before and after the read. They pin local
bytes, not the authenticity of the provider or source-to-price transformation.
