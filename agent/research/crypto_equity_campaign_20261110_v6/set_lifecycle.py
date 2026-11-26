"""One native isolated research store per process, no production state changes."""

import argparse
from pathlib import Path
from common import HERE, read
from finalize import lifecycle

parser = argparse.ArgumentParser()
parser.add_argument("--batch", required=True)
args = parser.parse_args()
out = HERE / "runtime" / args.batch
raw = read(out / "accounts.json")
keys = {r["key"] for r in raw}
rows = [
    r
    for r in read(HERE / "results.json")["accounts"] + read(HERE / "reassessment_results.json")["accounts"]
    if r["key"] in keys and Path(r["run_dir"]).parents[1] == out
]
assert len(rows) == len(raw) and {r["key"] for r in rows} == keys
lifecycle(out, rows)
