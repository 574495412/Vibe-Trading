# Original Carhart-named operator vs. research proxy: static-file arithmetic

**POST_HOC_ARITHMETIC_ONLY_NOT_ADMITTED.** This check was performed after the
Aethereal file and the research candidate had already been inspected; it is a
method diagnostic, not a preregistered economic test. It does not modify the
frozen candidate, select parameters, calculate future returns, or claim that
either factor is profitable or deployable.

The original project operator
[`academic_carhart_mom`](../../src/factors/zoo/academic/carhart_mom.py) computes
the sample cross-sectional z-score of `(P[t-21]-P[t-252]) /
(P[t-252] + 1e-12 * sign(P[t-252]))`. It has no point-in-time membership or
current-price filter. The research [`momentum_252_21`](momentum.py) instead
uses `P[t-21]/P[t-252]-1`, requires finite positive current and endpoint
prices, and optionally applies a supplied eligibility mask. With the same
valid positive price data, the equations are close at typical price scales,
but they are not identical, especially near the original epsilon or when
current prices and membership differ. Neither operator constructs the
published Carhart/French long-short portfolio; see the frozen research README.

The file is the previously downloaded Aethereal snapshot,
`data/aethereal_20261103/sp500-stock-prices.parquet`, SHA-256
`07eedb3d00d061e33293d95ffd8e21667b5ed418520618f29f236314b202fe43`.
For the same static `adj_close` matrix in both formulas, this script reads
2020–2025, pivots exact ticker labels onto the full XNYS session calendar,
does not forward-fill prices, and uses no historical membership mask. It
compares the four year-end sessions from 2022 through 2025. The input has
742,927 rows, 500 textual labels and no rows outside those XNYS sessions.
The full receipt also records environment and source-code hashes.

| Session | Both valid labels | Only one version valid | Largest absolute z-score difference |
| --- | ---: | ---: | ---: |
| 2022-12-30 | 491 | 0 | 6.870060076380469e-13 |
| 2023-12-29 | 493 | 0 | 1.0837553077180928e-11 |
| 2024-12-31 | 495 | 0 | 4.716227408607665e-13 |
| 2025-12-31 | 498 | 0 | 1.9628743075372768e-13 |

These are date-specific arithmetic observations, not out-of-sample economic
results. The provider says the dataset represents **current** S&P members;
historical security IDs, membership, adjustments, available vintages and
transaction prices are not established. The minute differences shown above
do not prove agreement on other dates, other scales, missing observations, or
other universes. As a distinct synthetic edge case, the old endpoint prices
`[1e-12, 2e-12, 3e-12]` and recent endpoint prices `[2e-12, 3e-12, 5e-12]`
yield original scores approximately `[0.57735, -1.15470, 0.57735]` and
proxy scores `[1.09109, -0.87287, -0.21822]`. This illustrates the epsilon's
material effect at that scale; it is not a market observation.

The script invokes the original and research functions directly, not through
the production registry. The [separate external registry adapter](REGISTRY_ZOO_ADAPTER.md)
has synthetic integration checks and does not modify the default zoo. Its
static price panel does not itself establish historical revision availability;
the separate version-aware research path is required for that model. Neither
path authenticates its data source or proves factor quality.

## Reproduce

From the repository root with the ignored data file present, and using the
recorded Python/NumPy/pandas/PyArrow/exchange-calendars environment:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.aethereal_factor_formula_diagnostic > /tmp/aethereal_formula.json
cmp /tmp/aethereal_formula.json agent/research/high_quality_factors/AETHEREAL_FACTOR_FORMULA_DIAGNOSTIC_RECEIPT.json
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest agent/research/high_quality_factors/test_registry_zoo_adapter.py agent/tests/factors/test_academic_samples.py -q --import-mode=importlib
```

The script checks the input and formula-code hashes before and after reading.
A hash pins bytes, not historical provenance, licensing, runtime authenticity,
or consistency with market events. The registry tests use synthetic data and
do not establish a real economic result.
