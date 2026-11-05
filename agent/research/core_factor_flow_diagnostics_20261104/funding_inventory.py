"""Inspect local funding event files without assuming their settlement schedule."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


def inventory(folder):
    rows = []
    for path in sorted(folder.glob("*_funding.parquet")):
        frame = pd.read_parquet(path)
        if "funding_rate" not in frame:
            raise ValueError(f"missing funding rate: {path.name}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append({"file": str(path.resolve()), "sha256": digest, "rows": len(frame),
                     "start": str(frame.index.min()), "end": str(frame.index.max()),
                     "null_rates": int(frame.funding_rate.isna().sum()),
                     "duplicate_timestamps": int(frame.index.duplicated().sum()),
                     "utc_index": str(frame.index.tz) == "UTC"})
    return {"schema": "funding-file-inventory.v1", "files": rows,
            "schedule_completeness_verified": False,
            "limitation": "Existence and timestamps do not establish historical settlement completeness; no missing funding is set to zero."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(inventory(args.folder), indent=2) + "\n")
