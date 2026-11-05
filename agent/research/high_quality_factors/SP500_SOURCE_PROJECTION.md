# S&P source-to-provider-layer verification

The locally retained Johnbrick 2026-10-31 `prices.parquet` has been copied into
a separately named provider-value layer, then independently checked in a fresh
Python process. **The output is NOT_ADMITTED and no factor, return, trade,
portfolio or economic result was calculated.** Its original publisher and
underlying data rights remain unverified, so the data files remain under the
Git-ignored `data/` directory and are not distributed by this research code.

## What was transformed and checked

The source's eleven columns are renamed with the `provider_` prefix only:
date, ticker, open, high, low, close, volume, adjusted close, dividends, stock
splits and source. Every source row and row-group order is preserved. No row is
sorted, removed, merged, deduplicated, filled or converted to another time
unit. Source labels are not asserted to be permanent security IDs, source
dates are not converted into historical availability instants, and provider
price names are not assertions of raw or executable prices.

The source had **12,293,944 rows in 123 row groups**. The separate verifier
compared every source and output column row by row: Arrow types and nullability,
null validity, timestamp unit, string values and exact IEEE-754 bit patterns
for each non-null floating-point value, including signed zero and NaN payloads.
It also checked row counts, row-group boundaries, field metadata and the
recorded column map. Source schema-level metadata is retained in base64 in the
producer receipt; it is deliberately absent from the renamed output schema,
so the original pandas column-name metadata cannot misdescribe the projection.

The pinned source is 235,659,025 bytes, SHA-256
`65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26`.
The local projected Parquet is 235,668,059 bytes, SHA-256
`57c725fb11b141bc438671e8fbb4075cbe3a9e05828254337bd262ab07a95096`.
The [producer receipt](SP500_SOURCE_PROJECTION_RECEIPT.json) records source and
output fingerprints, Arrow schemas and metadata, row-group sizes, code hash and
runtime. The [verification receipt](SP500_SOURCE_PROJECTION_VERIFY_RECEIPT.json)
records the independent checks and verifier hash; neither contains price rows.

On CPython 3.11.14, PyArrow 26.0.0 and NumPy 2.4.6, a second new process
reconstructed the full projection and its producer receipt byte for byte.
These bytes can vary with other Arrow or compression versions; a different
environment needs its own recorded output fingerprint and semantic verification.

## Reproduce locally

With the hash-matching source in `data/sp500_20261031/prices.parquet` and the
research environment installed, the following creates fresh outputs without
overwriting existing files:

```sh
vibe_projection_dir=$(mktemp -d -t vibe-sp500-projection)
PYTHONPATH=agent python -m research.high_quality_factors.sp500_source_projection \
  --source agent/research/high_quality_factors/data/sp500_20261031/prices.parquet \
  --output "$vibe_projection_dir/provider_values.parquet" \
  --receipt "$vibe_projection_dir/producer.json"
PYTHONPATH=agent python -m research.high_quality_factors.verify_sp500_source_projection \
  --source agent/research/high_quality_factors/data/sp500_20261031/prices.parquet \
  --projected "$vibe_projection_dir/provider_values.parquet" \
  --producer-receipt "$vibe_projection_dir/producer.json" \
  --output "$vibe_projection_dir/verification.json"
cmp "$vibe_projection_dir/provider_values.parquet" agent/research/high_quality_factors/data/sp500_20261031_projection/provider_values.parquet
cmp "$vibe_projection_dir/producer.json" agent/research/high_quality_factors/SP500_SOURCE_PROJECTION_RECEIPT.json
```

Producer and verifier use separately implemented readers, hash their inputs
and code before and after their respective work, and create output/receipt
files exclusively. A failure leaves an explicit failure receipt when receipt
creation succeeded; partial output must not be treated as complete. Checks are
not a cryptographic proof of the imported Python code or protection against an
adversarial filesystem race.

## Remaining admission boundary

Full correspondence proves that this transformation preserved this particular
source snapshot. It does **not** prove that the snapshot was accurate or
available historically, or that its ticker labels denote one security over
time. The source is an index universe, not the frozen US common-stock universe;
its mixed open-price bases, halt coverage, corporate-action timing, delisting
consideration, execution liquidity and usage rights remain unresolved. No
permanent-ID mapping, PIT membership or tradability panel has been invented.
Consequently this layer cannot be fed into the candidate account as admitted
data, and the candidate's economic quality remains UNKNOWN.
