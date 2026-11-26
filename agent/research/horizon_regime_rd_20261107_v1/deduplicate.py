"""Losslessly hard-link identical immutable OHLCV artifacts in completed runs."""

import argparse
import os
from pathlib import Path

from common import HERE, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    canonical, linked = {}, []
    for row in read(out / "accounts.json"):
        if row["status"] != "ok":
            continue
        run = Path(row["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        for path in sorted((run / "artifacts").glob("ohlcv_*.csv")):
            digest = sha(path)
            if digest not in canonical:
                canonical[digest] = path
                continue
            source = canonical[digest]
            if os.path.samefile(path, source):
                continue
            temp = path.with_suffix(".dedup-tmp")
            assert not temp.exists()
            size = path.stat().st_size
            os.link(source, temp)
            assert sha(temp) == digest
            os.replace(temp, path)
            linked.append({"file": str(path), "canonical": str(source), "sha256": digest, "duplicate_bytes": size})
    prior_file = out / "storage_deduplication.json"
    prior = read(prior_file) if prior_file.exists() else {"links": []}
    prior["links"] += linked
    prior["duplicate_bytes_removed"] = sum(x["duplicate_bytes"] for x in prior["links"])
    save(prior_file, prior)
    print("immutable_artifacts_linked", len(linked), "duplicate_bytes", sum(x["duplicate_bytes"] for x in linked))


if __name__ == "__main__":
    main()
