"""Compare four replacement limits on matching native account contracts."""

import argparse
import math
from pathlib import Path

from run_native import HERE, REPLACEMENT_LIMITS, read, save, sha


def account_contract(account):
    run = Path(account["run_dir"])
    config = read(run / "config.json")
    provenance = read(run / "research_provenance.json")
    assert sha(run / "config.json") == provenance["config_sha256"]
    assert sha(run / "data_bridge.yaml") == provenance["bridge_sha256"]
    assert sha(run / "code/signal_engine.py") == provenance["signal_sha256"]
    assert provenance["max_elective_replacements"] == REPLACEMENT_LIMITS[account["mode"]]
    assert config.pop("artifact_id") == account["artifact_id"]
    if account["complete"]:
        card = read(run / "run_card.json")
        for key in ("codes", "start_date", "end_date", "initial_cash", "source"):
            assert card["backtest"][key] == config[key]
        for key in ("max_drawdown", "total_return"):
            assert math.isclose(card["metrics"][key], account[key], abs_tol=2e-6)
        assert account["bench"]["status"] == "recorded"
        assert account["max_elective_replacements"] <= REPLACEMENT_LIMITS[account["mode"]]
    return config, provenance["source_sha256"], provenance["bridge_sha256"]


def effects(account, top10, drop1):
    if not all(row["complete"] for row in (account, top10, drop1)):
        return {"status": "unknown"}
    cagr_vs_top10 = account["calendar_cagr"] - top10["calendar_cagr"]
    cagr_vs_drop1 = account["calendar_cagr"] - drop1["calendar_cagr"]
    # Drawdown is stored as a negative return. A positive delta is an improvement.
    drawdown_vs_drop1 = account["max_drawdown"] - drop1["max_drawdown"]
    drawdown_vs_top10 = account["max_drawdown"] - top10["max_drawdown"]
    return {
        "status": "complete",
        "calendar_cagr_delta_vs_top10": cagr_vs_top10,
        "calendar_cagr_delta_vs_drop1": cagr_vs_drop1,
        "drawdown_improvement_vs_top10": drawdown_vs_top10,
        "drawdown_improvement_vs_drop1": drawdown_vs_drop1,
        "keeps_top10_return_advantage_and_reduces_drawdown": cagr_vs_top10 > 0 and drawdown_vs_drop1 > 0,
        "beats_top10_on_both": cagr_vs_top10 > 0 and drawdown_vs_top10 > 0,
        "beats_drop1_on_both": cagr_vs_drop1 > 0 and drawdown_vs_drop1 > 0,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--controls-batch", required=True)
    parser.add_argument("--follow-up-batch", required=True)
    args = parser.parse_args()
    controls_dir = HERE / "runtime" / args.controls_batch
    follow_up_dir = HERE / "runtime" / args.follow_up_batch
    control, trial = [read(directory / "results.json") for directory in (controls_dir, follow_up_dir)]
    assert read(controls_dir / "prepared.json") == read(follow_up_dir / "prepared.json")
    factor_summaries = [dict(result["factor_result"]) for result in (control, trial)]
    for summary in factor_summaries:
        summary.pop("output_dir")
    assert factor_summaries[0] == factor_summaries[1]

    original = {row["key"]: row for row in read(HERE / "results.json")["accounts"]}
    identical_controls = {}
    for account in control["accounts"]:
        old = original[account["key"]]
        old_artifacts = Path(old["run_dir"]) / "artifacts"
        artifacts = Path(account["run_dir"]) / "artifacts"
        identical_controls[account["key"]] = account["complete"] and all(
            sha(artifacts / f) == sha(old_artifacts / f) for f in ("equity.csv", "fills.jsonl")
        )

    all_accounts = control["accounts"] + trial["accounts"]
    accounts = {(row["cost"], row["claim"], row["mode"]): row for row in all_accounts}
    assert len(accounts) == len(all_accounts) == 16
    scenarios = []
    for cost in ("standard", "stress"):
        for claim in ("gross", "zero"):
            arms = {mode: accounts[cost, claim, mode] for mode in ("top10", "drop1", "drop2", "drop3")}
            contracts = [account_contract(row) for row in arms.values()]
            assert all(contract == contracts[0] for contract in contracts), (cost, claim)
            scenarios.append(
                {
                    "cost": cost,
                    "claim": claim,
                    "comparisons": {
                        mode: effects(arms[mode], arms["top10"], arms["drop1"]) for mode in ("drop2", "drop3")
                    },
                }
            )

    save(
        follow_up_dir / "comparison.json",
        {
            "controls_batch": str(controls_dir),
            "follow_up_batch": str(follow_up_dir),
            "same_config_engine_and_data_bridge_within_each_scenario": True,
            "controls_equal_to_archived_equity_and_fills": identical_controls,
            "factor_result": factor_summaries[0],
            "new_native_runs": trial["native_runs"],
            "new_bench_rows": trial["bench_rows"],
            "control_native_runs": control["native_runs"],
            "control_bench_rows": control["bench_rows"],
            "accounts": all_accounts,
            "scenarios": scenarios,
        },
    )


if __name__ == "__main__":
    main()
