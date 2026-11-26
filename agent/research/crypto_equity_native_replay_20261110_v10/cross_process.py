"""Restore four historical checkpoints in separate OS processes; never touch originals."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha


def worker(args):
    case = read(args.case)
    out = Path(args.case).parent
    os.environ.update(VIBE_TRADING_HOME=str(out / "isolated-home"), VIBE_TRADING_DATA_CACHE="false")
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.paper_trade.accounts import PaperAccounts
    from src.tools.paper_trade.native_next_open import NativeNextOpenStep

    p = read(HERE / "protocol.json")
    clock = datetime.fromisoformat(case["target"]).replace(hour=22, tzinfo=timezone.utc)
    step = NativeNextOpenStep(case["bundle"], p["rehearsal"]["start"], profile=case["profile"])
    store = PaperAccounts(path=Path(case["ledger"]), clock=lambda: clock, step=step)
    result = store.advance(case["account_id"], expected_revision=case["saved_revision"],
        to_date=case["target"], strategy_path=case["profile"])
    assert result["committed"] and result["account"]["account_state"] == case["expected_native_end_state"]
    history = store.history(case["account_id"])
    fills = [r for d in history for r in d["fills"]]
    expected = [json.loads(line) for line in (Path(case["bundle"]) / "artifacts/fills.jsonl").read_text().splitlines()]
    assert fills == [f for f in expected if f["timestamp"][:10] <= case["target"]]
    nav = [r for d in history for r in d["nav_series"]]
    assert len(nav) == len({r["date"] for r in nav})
    save(out / "worker_result.json", result)
    save(out / "worker_receipt.json", {"status": "pass", "pid": os.getpid(), "parent_pid": os.getppid(),
        "saved_revision": case["saved_revision"], "saved_date": case["saved_date"], "target": case["target"],
        "native_end_state_matches_original": True, "fills_exact": len(fills), "unique_nav_rows": len(nav),
        "scope": "restored_historical_test_checkpoint", "independent_forward_validation": False})


def parent(args):
    historical = read(HERE / "runtime/rehearsal_v1/completion.json")
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    cases = []
    for arm in historical["arms"]:
        for regime in ["T2", "T1"]:
            eligible = [s for s in arm["steps"] if s["pending_cash_intents"] and
                (s["day"] < "2024-05-28" if regime == "T2" else s["day"] >= "2024-05-28")]
            saved = eligible[0]
            sessions = pd.read_csv(Path(arm["bundle"]) / "artifacts/equity.csv")["timestamp"].tolist()
            target = sessions[sessions.index(saved["day"]) + 4]
            later = next(s for s in arm["steps"] if s["day"] == target)
            original_dir = HERE / "runtime/rehearsal_v1" / arm["policy"]
            account = read(original_dir / f"revision_{saved['revision']:02d}.json")["account"]
            expected = read(original_dir / f"revision_{later['revision']:02d}.json")["account"]["account_state"]
            folder = out / (arm["policy"] + "_" + regime)
            folder.mkdir()
            ledger = folder / "restored-historical-checkpoint.db"
            # SQLite backup and restoration only in a new isolated copy.
            with sqlite3.connect(Path(arm["ledger"]).resolve().as_uri() + "?mode=ro", uri=True) as source:
                with sqlite3.connect(ledger) as dest:
                    source.backup(dest)
                    dest.execute("UPDATE accounts SET document=? WHERE id=?", (json.dumps(account), arm["account_id"]))
                    dest.execute("DELETE FROM steps WHERE revision>?", (saved["revision"],))
            case = {"policy": arm["policy"], "regime": regime, "ledger": str(ledger), "bundle": arm["bundle"],
                "account_id": arm["account_id"], "profile": account["account_state"]["paper_profile"],
                "saved_revision": saved["revision"], "saved_date": saved["day"], "target": target,
                "expected_native_end_state": expected, "original_ledger_sha256": sha(arm["ledger"])}
            save(folder / "case.json", case)
            cases.append({"path": str(folder / "case.json"), "sha256": sha(folder / "case.json")})
    plan = {"frozen_at_utc": datetime.now(timezone.utc).isoformat(), "rule": "first saved pending checkpoint per arm/T1/T2;advance4observed sessions in new OS process",
        "script_sha256": sha(__file__), "parent_pid": os.getpid(), "cases": cases,
        "source_completion_sha256": sha(HERE / "completion_v1.json"), "new_financial_policy": False}
    plan["prior_setup_failure_sha256"] = sha(HERE / "cross_process_setup_failure.json")
    save(HERE / "cross_process_plan.json", plan)
    receipts = []
    for case in cases:
        path = Path(case["path"])
        assert sha(path) == case["sha256"]
        with (path.parent / "worker.log").open("w") as log:
            result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", "--case", str(path)],
                stdout=log, stderr=subprocess.STDOUT)
        assert result.returncode == 0, str(path.parent / "worker.log")
        receipt = read(path.parent / "worker_receipt.json")
        assert receipt["pid"] != os.getpid() and receipt["parent_pid"] == os.getpid()
        receipt.update(policy=read(path)["policy"], regime=read(path)["regime"], case_path=str(path),
            worker_result_sha256=sha(path.parent / "worker_result.json"))
        receipts.append(receipt)
        save(out / "progress.json", receipts)
        print("CROSS_PROCESS", receipt["policy"], receipt["regime"], receipt["status"], flush=True)
    for arm in historical["arms"]:
        case = next(read(c["path"]) for c in cases if read(c["path"])["policy"] == arm["policy"])
        assert sha(arm["ledger"]) == case["original_ledger_sha256"]
    save(HERE / "cross_process_results.json", {"status": "pass", "separate_worker_processes": len(receipts),
        "receipts": receipts, "original_ledgers_unchanged": True, "independent_forward_validation": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--case")
    parser.add_argument("--batch", default="cross_process_v2")
    args = parser.parse_args()
    worker(args) if args.worker else parent(args)
