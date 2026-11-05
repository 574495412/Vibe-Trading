# Local input bundle: synthetic and unadmitted data only

`input_bundle.py` binds a local copy of original input bytes, eight named
research panels and explicit corporate-action records to a versioned manifest.
It can inspect a bundle and run the existing fixture runner only when the
caller labels the bundle `synthetic`. This label is **not authenticated**:
the program cannot prove that the caller actually generated the data. A bundle
labeled `unadmitted_real` is inspectable but this entry point refuses to run it.
Both results remain `UNKNOWN`; the interface is not a real-data admission gate.

## Schema v1

The bundle root has only `manifest.json`, `corporate_actions.json`, `sources/`,
and one Parquet file for each named input: `raw_open`, `raw_close`,
`adjusted_close`, `membership`, `membership_known_at`, `session_open_at`,
`trade_status`, and `trade_status_known_at`. The `session_open_at` file has a
single identically named column and is loaded as a Series. Other files are
aligned date-by-permanent-ID DataFrames. The calendar and all availability
columns are explicitly timezone-aware; missing membership, status and
availability observations remain missing. No timestamp, ID, price, payment,
security membership, halt state or company action is inferred.

Corporate actions are a JSON array with **all** `CorporateAction` fields
explicit in each object. Time fields are timezone-aware ISO instants or null;
required effective and known instants cannot be null. Values and stock ratios
are finite JSON numbers or null where appropriate, not numeric strings.
Business-specific action validation still occurs in the research runner.
`sources/0000.bin`, `sources/0001.bin`, and so on contain the caller-supplied
source bytes copied in sequence, without assuming their names identify
securities. The manifest records `format`, the caller's `kind`, an `origin`
object with explicit `description`, `version`, `license_status`, and `uri`,
the exact fixed file table with byte sizes and SHA-256, and normalized hashes
of all eight panels and the action list. Origin fields are statements, not
verified licensing or provenance.

## Use

In Python, construct the eight-panel dictionary and a `CorporateAction` list
from an independently documented transformation. Call
`write_bundle(new_directory, frames, actions, kind=..., origin=..., sources=[...])`.
Source files are copied and hashed in chunks. A new directory is required;
failed or interrupted construction is retained incomplete and cannot be
silently overwritten. The writer verifies the normalized Parquet round-trip
before writing its completion manifest.

For an inspection-only example with invented values:

```python
from pathlib import Path
from tempfile import mkdtemp
import pandas as pd
from research.high_quality_factors.input_bundle import main, write_bundle

base = Path(mkdtemp(prefix="vibe-bundle-example-"))
dates = pd.date_range("2024-01-02 16:00", periods=3, freq="B", tz="America/New_York")
ids = ["A", "B"]
price = pd.DataFrame(100.0, index=dates, columns=ids)
member = pd.DataFrame(True, index=dates, columns=ids, dtype="boolean")
openings = pd.Series(dates.normalize() + pd.Timedelta(hours=9, minutes=30),
                     index=dates, name="session_open_at")
member_known = pd.DataFrame({name: dates - pd.Timedelta(minutes=1) for name in ids}, index=dates)
status_known = pd.DataFrame({name: openings - pd.Timedelta(minutes=1) for name in ids}, index=dates)
frames = {"raw_open": price, "raw_close": price, "adjusted_close": price,
          "membership": member, "membership_known_at": member_known,
          "session_open_at": openings, "trade_status": pd.DataFrame("allowed", index=dates, columns=ids),
          "trade_status_known_at": status_known}
source = base / "invented-source.bin"
source.write_bytes(b"synthetic demonstration only")
write_bundle(base / "bundle", frames, [], kind="synthetic",
             origin={"description": "invented example", "version": "1",
                     "license_status": "synthetic", "uri": "local:example"}, sources=[source])
assert main(["inspect", str(base / "bundle"), "--output", str(base / "inspect.json")]) == 0
print(base)
```

This three-session sample only demonstrates inspection; it cannot satisfy the
fixture runner's full 2004–2026 calendar requirement.

From the repository root, with the research environment installed:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.input_bundle inspect /path/to/bundle --output /path/outside/bundle-inspect.json
PYTHONPATH=agent python -m research.high_quality_factors.input_bundle run /path/to/synthetic-bundle --output /path/outside/bundle-run.json
```

Receipt files are created exclusively outside the bundle tree. Failed loads or
runner errors retain an `UNKNOWN` failure receipt; existing output is never
overwritten. The runner records the bundle manifest hash, input/output hashes,
its own file and this protocol's hashes, PyArrow version, and the fixture runner's environment and
component hashes. Inspect and run check manifest/file consistency around
loading; run rechecks the manifest and files after execution.

## Limits

- File hashes bind bytes checked at those points, not the publisher's identity,
  legal right to use them, completeness or historical availability. They do not
  prove that any copied source file was used to generate the stored panels.
- Read/write checks are not an adversarial filesystem snapshot. Directory
  replacement or a change restored between checks is not ruled out. Python's
  already imported code is not cryptographically bound to the disk files; a
  fresh process narrows that gap but is not an authenticated execution.
- The current runner materializes wide panels and has not established capacity
  for the full US historical universe. These tests exercise synthetic inputs;
  they are not account results, data admission, paper trading or deployment.
- No real data in the existing downloads is promoted by this bundle. Source
  identity, original versus adjusted prices, historical publication time,
  delisting terms, corporate actions and execution evidence remain separate
  requirements of the frozen research contract.
