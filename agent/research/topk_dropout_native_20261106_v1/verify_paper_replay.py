"""Verify the admitted next-open candidate in an isolated native SQLite paper ledger."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys

import pandas as pd

from paper_next_open import NextOpenStep, PROFILE
from run_native import HERE, ROOT, read, save, sha


def evidence(out, run, account_id, store):
    source = run / "artifacts"
    history = store.history(account_id)
    nav = [r for revision in history for r in revision["nav_series"]]
    fills = [r for revision in history for r in revision["fills"]]
    last = nav[-1]["date"]
    expected_nav = pd.read_csv(source / "equity.csv", index_col=0).loc[:last, "equity"]
    assert [r["date"] for r in nav] == list(expected_nav.index)
    for actual, expected in zip(nav, expected_nav, strict=True):
        assert math.isclose(actual["equity"], expected, abs_tol=1e-7, rel_tol=0)
    expected_fills = [json.loads(line) for line in (source / "fills.jsonl").read_text().splitlines()]
    assert fills == [row for row in expected_fills if row["timestamp"][:10] <= last]
    expected_cash = {row["date"]: row for row in read(source / "cash_account_journal.json")}
    for row in nav:
        cash = expected_cash[row["date"]]
        assert math.isclose(row["cash"], cash["available_cash"], abs_tol=1e-7, rel_tol=0)
        assert math.isclose(row["cash_including_claims"], cash["capital_including_claims"], abs_tol=1e-7, rel_tol=0)
    account = store.get(account_id)
    state = account["account_state"]
    old_positions = pd.read_csv(source / "positions.csv", index_col=0).loc[last]
    actual_positions = {row["symbol"]: row["qty"] for row in state["positions"]}
    assert set(actual_positions) == set(old_positions[old_positions.gt(1e-8)].index)
    for symbol, qty in actual_positions.items():
        quotes = pd.read_csv(source / f"ohlcv_{symbol}.csv", index_col=0)
        close = quotes.at[last, "close"]
        assert math.isclose(qty * close / nav[-1]["equity"], old_positions[symbol], abs_tol=1e-10)
    save(
        out / "verification.json",
        {
            "account_id": account_id,
            "database": str(store.path),
            "revision": account["revision"],
            "start": nav[0]["date"],
            "end": last,
            "nav_rows": len(nav),
            "fill_rows": len(fills),
            "last_equity": nav[-1]["equity"],
            "last_state": state,
            "same_native_fill_cash_position_and_nav_evidence": True,
            "process_restart_between_revisions": True,
            "stale_revision_rejected": True,
            "live_or_forward": False,
        },
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=("open", "resume", "flat-before-first-rebalance"))
    p.add_argument("--batch", required=True)
    args = p.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.paper_trade.accounts import AccountConflict, PaperAccounts

    out = HERE / "runtime" / args.batch
    admitted = HERE / "runtime/factor_round_7"
    candidate = read(admitted / "admission.json")["candidates"]["filing_overlay"]
    assert candidate["paper_eligible"]
    scenario = next(row for row in candidate["scenarios"] if row["cost"] == "standard" and row["claim"] == "gross")
    run = Path(scenario["account"]["run_dir"])
    metadata = read(admitted / "candidate_inputs.json")["filing_overlay"]
    assert all(sha(Path(path)) == expected for path, expected in metadata["bridge_inputs"].items())
    os.environ["VIBE_TRADING_DATA_CACHE"] = "false"
    clock = [datetime(2023, 4, 3, 12, tzinfo=timezone.utc)]
    step = NextOpenStep(run, "2023-04-03")

    if args.phase == "flat-before-first-rebalance":
        out.mkdir(parents=True, exist_ok=False)
        clock[0] = datetime(2023, 4, 4, 12, tzinfo=timezone.utc)
        step = NextOpenStep(run, "2023-04-04")
        store = PaperAccounts(path=out / "accounts.db", step=step, clock=lambda: clock[0])
        account = store.create(label="Historical no-rebalance test", market="us", account_state={"cash": 10_000})
        clock[0] = datetime(2023, 4, 29, 12, tzinfo=timezone.utc)
        result = store.advance(account["id"], expected_revision=0, to_date="2023-04-28", strategy_path=PROFILE)
        assert result["committed"] and result["account"]["revision"] == 1
        assert not result["result"]["fills"]
        assert all(row["equity"] == row["cash"] == 10_000 for row in result["result"]["nav_series"])
        assert result["account"]["account_state"]["positions"] == []
        save(out / "verification.json", result)
    elif args.phase == "open":
        out.mkdir(parents=True, exist_ok=False)
        store = PaperAccounts(path=out / "accounts.db", step=step, clock=lambda: clock[0])
        account = store.create(label="Filing overlay historical replay", market="us", account_state={"cash": 10_000})
        save(out / "account.json", {"account_id": account["id"], "profile": PROFILE, "run_dir": str(run)})
        clock[0] = datetime(2024, 6, 1, 12, tzinfo=timezone.utc)
        result = store.advance(account["id"], expected_revision=0, to_date="2024-05-31", strategy_path=PROFILE)
        assert result["committed"] and result["account"]["revision"] == 1
    else:
        store = PaperAccounts(path=out / "accounts.db", step=step, clock=lambda: clock[0])
        account_id = read(out / "account.json")["account_id"]
        clock[0] = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)
        assert store.get(account_id)["revision"] == 1
        try:
            store.advance(account_id, expected_revision=0, to_date="2026-08-31", strategy_path=PROFILE)
        except AccountConflict:
            pass
        else:
            raise AssertionError("stale revision committed")
        result = store.advance(account_id, expected_revision=1, to_date="2026-08-31", strategy_path=PROFILE)
        assert result["committed"] and result["account"]["revision"] == 2
        evidence(out, run, account_id, store)


if __name__ == "__main__":
    main()
