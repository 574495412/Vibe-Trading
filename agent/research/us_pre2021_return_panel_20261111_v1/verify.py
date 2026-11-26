"""Read-only seal verifier; reports no alpha/backtest completion."""
from prepare import HERE, read, sha


def main():
    completion = read(HERE / "completion.json")
    for relative, digest in completion["files"].items():
        assert sha(HERE / relative) == digest, relative
    for path, digest in completion["immutable_references"].items():
        assert sha(path) == digest, path
    assert completion["checkpoint_complete"] and not completion["broader_goal_complete"]
    assert not completion["full_strategy_universe_ready"]
    assert completion["native_strategy_accounts"] == completion["factor_analysis_calls"] == 0
    assert not completion["production_eligible"]
    print("VERIFIED", len(completion["files"]), "checkpoint files,", len(completion["immutable_references"]), "immutable references; full strategy remains incomplete")


if __name__ == "__main__":
    main()
