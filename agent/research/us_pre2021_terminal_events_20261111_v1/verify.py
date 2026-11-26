"""Verify immutable bytes and protocol versions, without rerunning providers."""
from common import HERE, read, sha


def main():
    seal = read(HERE / "completion.json")
    for relative, digest in seal["sha256"].items():
        assert sha(HERE / relative) == digest, relative
    for path, digest in seal["external_immutable_references_sha256"].items():
        assert sha(path) == digest, path
    for owner in read(HERE / "verification.json")["protocol_owner_resolution"]:
        assert sha(owner["resolved_file"]) == owner["sha256"]
    assert seal["this_directory_native_accounts"] == seal["native_factor_analysis_calls"] == 0
    assert seal["full_strategy_universe_ready"] is False
    print("VERIFIED_TERMINAL_EVENTS", len(seal["sha256"]), "files", len(seal["external_immutable_references_sha256"]), "immutable references")


if __name__ == "__main__":
    main()
