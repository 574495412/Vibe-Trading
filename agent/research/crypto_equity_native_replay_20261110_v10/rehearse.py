"""Restartable historical engineering ledgers; no prospective performance claim."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import os
import sys

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha


def matches(actual, expected, label):
    """Inspect every typed native field; allow only artifact float serialization noise."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected), label
        for k, v in expected.items():
            matches(actual[k], v, label + "." + k)
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), label
        for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
            matches(a, b, label + "." + str(i))
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        assert np.isclose(actual, expected, rtol=1e-12, atol=1e-8), (label, actual, expected)
    else:
        assert actual == expected, (label, actual, expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    p = read(HERE / "protocol.json")
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_DATA_CACHE="false")
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.paper_trade.accounts import AccountConflict, PaperAccounts
    from src.tools.paper_trade.native_next_open import NativeNextOpenStep

    rp = p["rehearsal"]
    arms = [r for r in p["parents"] if (r["window"], r["cost"], r["claim"]) == ("full", "standard", "gross")]
    assert len(arms) == 2
    boundaries = {rp["start"], rp["end"], "2024-06-07", "2024-06-10", "2024-06-11"}
    coverage = []
    for arm in arms:
        artifact = Path(arm["run_dir"]) / "artifacts"
        sessions = pd.read_csv(artifact / "equity.csv")["timestamp"].tolist()
        retry = read(artifact / "cash_rebalance_retry.json")
        for regime, pred in [("T+2", lambda d: d < "2024-05-28"), ("T+1", lambda d: d >= "2024-05-28")]:
            birth = next(r for r in retry if r["event"] == "enqueue" and pred(r["date"]) and r["date"] <= rp["end"])
            i = sessions.index(birth["date"])
            selected = [sessions[i + offset] for offset in (0, 1, 4)]
            boundaries.update(selected)
            coverage.append({"policy": arm["policy"], "settlement_regime": regime,
                "birth": birth, "selected_boundaries": selected})
    boundaries = sorted(boundaries)
    assert all(rp["start"] <= d <= rp["end"] for d in boundaries)
    save(out / "boundary_selection.json", {"boundaries": boundaries, "coverage": coverage,
        "selected_from": "already observed journals for event coverage; no returns used"})
    rows = []
    for arm in arms:
        policy = arm["policy"]
        bundle = Path(arm["run_dir"])
        artifacts = bundle / "artifacts"
        reference = {
            "equity": pd.read_csv(artifacts / "equity.csv"),
            "cash": read(artifacts / "cash_account_journal.json"),
            "fills": [__import__("json").loads(line) for line in (artifacts / "fills.jsonl").read_text().splitlines()],
            "actions": read(artifacts / "corporate_action_journal.json"),
            "retry": read(artifacts / "cash_rebalance_retry.json"),
            "targets": pd.read_csv(artifacts / "target_positions.csv", index_col=0),
        }
        ledger = out / policy / "historical-rehearsal.db"
        profile = "historical-native-rehearsal-" + policy
        clock = [datetime.fromisoformat(rp["start"]).replace(tzinfo=timezone.utc) - pd.Timedelta(days=1) + pd.Timedelta(hours=22)]

        def reopen():
            return PaperAccounts(path=ledger, clock=lambda: clock[0],
                step=NativeNextOpenStep(bundle, rp["start"], profile=profile))

        store = reopen()
        account = store.create(label="Historical engineering rehearsal " + policy, market="us",
            account_state={"cash": 10000}, start="next_session")
        assert account["start_on"] == rp["start"]
        row = {"policy": policy, "account_id": account["id"], "ledger": str(ledger),
            "bundle": str(bundle), "evidence_scope": "historical_engineering_rehearsal",
            "independent_forward_validation": False, "steps": []}
        rows.append(row)
        cumulative = {k: [] for k in ["nav_series", "fills", "corporate_actions", "rebalance_evidence", "cash_retry_evidence"]}
        for revision, day in enumerate(boundaries):
            print("REHEARSE", policy, revision + 1, day, flush=True)
            clock[0] = datetime.fromisoformat(day).replace(hour=22, tzinfo=timezone.utc)
            store = reopen()
            answer = store.advance(account["id"], expected_revision=revision, to_date=day, strategy_path=profile)
            assert answer["committed"]
            result = answer["result"]
            assert result["independent_forward_validation"] is False
            for k in cumulative:
                cumulative[k].extend(result[k])
            expected_fills = [f for f in reference["fills"] if f["timestamp"][:10] <= day]
            matches(cumulative["fills"], expected_fills, "fills")
            matches(cumulative["corporate_actions"], [r for r in reference["actions"] if r["processed_session"] <= day], "actions")
            matches(cumulative["cash_retry_evidence"], [r for r in reference["retry"] if r["date"] <= day], "retry")
            equity = reference["equity"].query("timestamp <= @day")
            cash = [r for r in reference["cash"] if r["date"] <= day]
            assert len(cumulative["nav_series"]) == len(equity) == len(cash)
            nav_error = cash_error = 0.
            for actual, (_, expected), c in zip(cumulative["nav_series"], equity.iterrows(), cash, strict=True):
                assert actual["date"] == expected["timestamp"] == c["date"]
                nav_error = max(nav_error, abs(actual["equity"] - expected["equity"]))
                cash_error = max(cash_error, abs(actual["cash"] - c["available_cash"]),
                    abs(actual["cash_including_claims"] - c["capital_including_claims"]))
            assert max(nav_error, cash_error) < 1e-6
            for decision in cumulative["rebalance_evidence"]:
                expected = reference["targets"].loc[decision["date"]]
                expected = {s: float(w) for s, w in expected.items() if w != 0}
                matches(decision["targets"], expected, "monthly_targets")
            state = answer["account"]["account_state"]
            assert not any(f["reason"] == "end_of_backtest" for f in cumulative["fills"])
            assert len(store.history(account["id"])) == revision + 1
            with_stale = False
            try:
                store.advance(account["id"], expected_revision=revision, to_date=day, strategy_path=profile)
            except AccountConflict:
                with_stale = True
            assert with_stale
            step = {"revision": revision + 1, "day": day, "nav_rows_checked": len(equity),
                "fills_checked": len(expected_fills), "monthly_targets_checked": len(cumulative["rebalance_evidence"]),
                "actions_checked": len(cumulative["corporate_actions"]),
                "retry_journal_rows_checked": len(cumulative["cash_retry_evidence"]),
                "pending_cash_intents": state["cash_retry_pending"], "cash_receivables": state["cash_receivables"],
                "max_nav_error": nav_error, "max_cash_error": cash_error,
                "native_position_count": len(state["native_positions"]),
                "restart_and_stale_revision_checked": True, "state_prefix_sha256": state["prefix_sha256"]}
            row["steps"].append(step)
            save(out / policy / f"revision_{revision+1:02d}.json", answer)
            save(out / "progress.json", rows)
        row.update(status="pass", nav_rows=len(cumulative["nav_series"]), fills=len(cumulative["fills"]),
            actions=len(cumulative["corporate_actions"]), final_revision=len(boundaries))
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    save(out / "completion.json", {"status": "pass", "arms": rows, "boundaries": boundaries,
        "all_fills_actions_retry_cash_NAV_monthly_targets_match": True,
        "independent_forward_validation": False, "historical_test_ledgers_only": True,
        "orders_sent": 0, "services_changed": 0})


if __name__ == "__main__":
    main()
