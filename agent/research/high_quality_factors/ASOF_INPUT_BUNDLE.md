# Version-aware input bundle v2

This separate format stores the complete as-of price version table for the
experimental version-aware research runner. It is incompatible with the
static-panel v1 bundle: there is no fabricated `adjusted_close` history.
Inspection never admits data. A bundle declared `unadmitted_real` is explicitly
blocked from running through this interface. A bundle declared `synthetic` can
exercise the fixture runner, but this label is a caller statement, not proof
that the data are artificial. Every result remains **UNKNOWN**.

## Stored inputs

The root contains `manifest.json`, `corporate_actions.json`, `sources/`, and
eight fixed Parquet files named `raw_open`, `raw_close`, `versions`,
`membership`, `membership_known_at`, `session_open_at`, `trade_status`, and
`trade_status_known_at`. The opening-time file is a one-column named Series;
the other daily panels share the same ordered timezone-aware session index and
security columns. Missing membership/status observations and missing known
times are preserved; none is inferred from a ticker or market date.

The `versions` table contains exactly `id`, `price_date`, `known_at`,
`revision_id`, `state`, and `adjusted_close`. Both timestamps are explicit,
timezone-aware and nonmissing; `known_at` may not precede the price-date
close. All rows and their order are retained, including same-time conflicts,
later corrections, and `missing` or `withdrawn` records with no price. The
bundle checks types and timestamps, not the source's truth or completeness.
The existing as-of factor selects versions independently for each signal date.

The action JSON explicitly records every `CorporateAction` field; timestamps
are timezone-aware ISO instants, and numeric fields are finite numbers rather
than strings. The manifest stores format and caller-declared origin, fixed file
names, byte lengths and SHA-256 fingerprints, and normalized hashes of all
eight frames plus actions. `sources/0000.bin` and following numbered files are
streamed copies of caller-supplied original bytes; their relationship to the
stored normalized rows is **not established by hashing**.

## Use and boundaries

Supply already prepared `frames`, a `CorporateAction` list and at least one
source file to `write_asof_bundle(new_directory, frames, actions, kind=...,
origin=..., sources=[...])`. It exclusively creates a new directory and writes
the completion manifest only after a byte/normalized round trip. An incomplete
directory remains for investigation and cannot silently be overwritten.

With the pinned research environment and repository root as working directory:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.asof_input_bundle inspect /path/to/bundle --output /path/outside/asof-inspect.json
PYTHONPATH=agent python -m research.high_quality_factors.asof_input_bundle run /path/to/synthetic-bundle --output /path/outside/asof-run.json
```

The input tree cannot contain the output receipt, including through a resolved
path alias. Output files are exclusively created; failed inspection or run
retains an `UNKNOWN` failure receipt. The run records the original manifest
hash, normalized input and output hashes, component/protocol hashes, this
entrypoint, shared helper and this protocol file hashes, and the PyArrow version. It rechecks
bundle files and manifest after calculation. The tests run one full-calendar
invented bundle in two fresh Python processes and compare their full receipts.

File hashes do not prove the source's license, that original bytes produced the
stored panels, permanent-ID mapping, point-in-time publication or version
completeness, raw/executable price basis, corporate actions or fill realism.
Per-endpoint version selection does not establish coherent adjusted-price
snapshots. These local checks do not prevent every adversarial directory race,
nor prove that imported Python code is identical to files hashed later.
Full-market memory and runtime have not been validated. No downloaded real
dataset has passed the frozen research contract through this bundle.
