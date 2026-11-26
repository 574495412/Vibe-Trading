"""Read-only verification, including when current workspace owners later change."""
import sqlite3
from common import HERE, read, sha


def main():
    seal = read(HERE / "completion.json")
    for relative, digest in seal["sha256"].items():
        assert sha(HERE / relative) == digest, relative
    for path, digest in seal["external_immutable_references_sha256"].items():
        assert sha(path) == digest, path
    archived = {r["source"]:r for r in read(HERE / "runtime/owners_after/manifest.json")["owners"]}
    manifest = read(HERE / "runtime/accounts_v1/batch_manifest.json")
    for path, digest in manifest["source_hashes"].items():
        if path in archived:
            assert sha(archived[path]["archive"]) == digest
        else:
            assert sha(path) == digest
    for row in read(HERE / "protocol.json")["source_owners_before"].values():
        assert sha(row["archive"]) == row["sha256"]
    db = sqlite3.connect(f"file:{HERE / 'runtime/accounts_v1/strategy_store.db'}?mode=ro", uri=True)
    assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert db.execute("select count(*) from bench_history").fetchone() == (24,)
    assert db.execute("select count(*) from artifacts where status='disabled'").fetchone() == (24,)
    db.close()
    print("VERIFIED_NATIVE_SUCCESSOR", len(seal["sha256"]), "sealed files; 24 actual benches")


if __name__ == "__main__":
    main()
