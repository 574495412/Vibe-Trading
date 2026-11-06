"""Bind each batch's frozen inputs and native account evidence."""
import argparse
import sqlite3
import subprocess
from pathlib import Path

from common import HERE, R, ROOT, read, save, sha

BATCHES = (
    HERE,
    R / "expanded_asset_mix_native_20261106_v1",
    R / "expanded_hk_pool_native_20261106_v1",
    R / "expanded_us_acm_native_20261106_v1",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for batch in BATCHES:
        target = batch / "seal.json"
        if args.check:
            seal = read(target)
            for path, digest in seal["sha256"].items():
                assert sha(path) == digest, path
            print(batch.name, len(seal["sha256"]), "files verified")
            continue

        assert not target.exists(), target
        protocol = read(batch / "protocol.json")
        prepared = read(batch / "prepared.json")
        assert sha(batch / "protocol.json") == prepared["protocol_sha256"]
        for path, digest in (
            protocol["source_hashes"] | prepared["input_hashes"] | prepared["decision_hashes"]
        ).items():
            assert sha(path) == digest, path
        verification = read(batch / "verification.json")
        db = batch / "runtime/main_v1/strategy_store.db"
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
            observed = {row[0] for row in connection.execute("select artifact_id from bench_history")}
        assert observed == {x["artifact_id"] for x in verification["accounts"] if x["complete"]}
        assert len(observed) == verification["bench_rows"]
        paths = {
            path
            for path in batch.rglob("*")
            if path.is_file()
            and path != target
            and "__pycache__" not in path.parts
            and "matplotlib" not in path.parts
            and not path.name.endswith(("-wal", "-shm"))
        }
        paths.update(
            {
                ROOT / "agent/src/quantlib/multi_asset_strategies.py",
                ROOT / "agent/tests/test_multi_asset_strategies.py",
            }
        )
        paths.update(Path(p) for p in protocol["source_hashes"])
        paths.update(Path(p) for p in prepared["input_hashes"])
        paths.update(Path(p) for p in prepared["decision_hashes"])
        save(target, {
            "repository_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "bench_rows": len(observed),
            "sha256": {str(p): sha(p) for p in sorted(paths)},
        })
        print(batch.name, len(paths), "files sealed", len(observed), "benches")


if __name__ == "__main__":
    main()
