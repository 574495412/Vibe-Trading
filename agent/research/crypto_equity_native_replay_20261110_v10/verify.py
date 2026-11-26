"""Read actual native benches, financial artifacts and historical SQLite steps."""

from pathlib import Path
import json
import sqlite3

import numpy as np
import pandas as pd
import yaml

from common import HERE, read, save, sha


def connect(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def main():
    protocol = read(HERE / "protocol.json")
    for f, d in {**protocol["source_hashes"], **protocol["input_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(f) == d, f
    for version in ["crypto_equity_entry_quality_20261110_v8", "crypto_equity_liquidity_20261110_v9"]:
        for f, d in read(HERE.parent / version / "completion.json")["evidence_hashes"].items():
            assert sha(f) == d, f
    out = HERE / "runtime/accounts_v1"
    completion = read(out / "completion.json")
    assert completion["attempts"] == completion["successes"] == completion["benches"] == 16
    rows = read(out / "accounts.json")
    assert len(rows) == 16
    assert {r["key"] for r in rows} == {r["key"] for r in protocol["parents"]}
    hypotheses = {h["hypothesis_id"]: h for h in read(out / "hypotheses.json")}
    pairs = []
    with connect(out / "strategy_store.db") as db:
        assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0] == 16
        for row in rows:
            assert row["status"] == "ok"
            run, parent = Path(row["run_dir"]), Path(row["parent_run_dir"])
            assert read(run / "state.json")["status"] == "success"
            assert any(card["backtest_run_dir"] == str(run)
                for card in hypotheses[row["hypothesis_id"]]["run_cards"])
            receipt = read(run / "backtest_tool_receipt.json")
            assert receipt["status"] == "ok" and receipt["exit_code"] == 0
            assert receipt["bench_record"]["status"] == "recorded"
            bench = db.execute("SELECT * FROM bench_history WHERE artifact_id=?", (row["artifact_id"],)).fetchall()
            assert len(bench) == 1 and bench[0]["run_dir"] == str(run) and bench[0]["bench_type"] == "initial"
            artifact = dict(db.execute("SELECT * FROM artifacts WHERE id=?", (row["artifact_id"],)).fetchone())
            assert artifact["status"] == "benching" and artifact["hypothesis_id"] == row["hypothesis_id"]
            cfg, prior = read(run / "config.json"), read(parent / "config.json")
            for doc in [cfg, prior]:
                doc.pop("artifact_id", None)
                doc.pop("bench_type", None)
            assert cfg == prior
            assert sha(run / "code/signal_engine.py") == sha(parent / "code/signal_engine.py")
            provenance = read(run / "research_provenance.json")
            for f, k in [("config.json", "config_sha256"), ("data_bridge.yaml", "bridge_sha256"), ("code/signal_engine.py", "signal_sha256")]:
                assert sha(run / f) == provenance[k]
            for f, d in provenance["input_hashes"].items():
                assert sha(f) == d
            new_bridge = yaml.safe_load((run / "data_bridge.yaml").read_text())
            old_bridge = yaml.safe_load((parent / "data_bridge.yaml").read_text())
            for new, old in zip(new_bridge["sources"], old_bridge["sources"], strict=True):
                assert sha(new["path"]) == sha(old["path"])
                new.pop("path")
                old.pop("path")
            assert new_bridge == old_bridge
            parity = {f: {"current_sha256": sha(run / "artifacts" / f), "parent_sha256": sha(parent / "artifacts" / f)}
                for f in protocol["financial_parity_files"]}
            assert all(v["current_sha256"] == v["parent_sha256"] for v in parity.values())
            metrics = pd.read_csv(run / "artifacts/metrics.csv").iloc[0]
            for name in ["sharpe", "annual_return", "max_drawdown", "calmar"]:
                if name in metrics and bench[0][name] is not None:
                    assert np.isclose(metrics[name], bench[0][name], rtol=1e-9, atol=1e-8)
            pairs.append({"key": row["key"], "run_dir": str(run), "parent_run_dir": str(parent),
                "actual_bench": dict(bench[0]), "artifact_status": artifact["status"], "financial_artifacts": parity})
    historical = read(HERE / "runtime/rehearsal_v1/completion.json")
    assert historical["status"] == "pass" and historical["independent_forward_validation"] is False
    ledgers = []
    for arm in historical["arms"]:
        with connect(arm["ledger"]) as db:
            accounts = db.execute("SELECT * FROM accounts").fetchall()
            assert len(accounts) == 1 and accounts[0]["id"] == arm["account_id"]
            account = json.loads(accounts[0]["document"])
            steps = db.execute("SELECT * FROM steps ORDER BY revision").fetchall()
            assert [s["revision"] for s in steps] == list(range(1, len(historical["boundaries"]) + 1))
            assert account["revision"] == len(steps) and account["last_date"] == protocol["rehearsal"]["end"]
            docs = [json.loads(s["document"]) for s in steps]
            assert all(d["evidence_scope"] == "native_execution_replay" and d["independent_forward_validation"] is False for d in docs)
            nav = [r for d in docs for r in d["nav_series"]]
            fills = [r for d in docs for r in d["fills"]]
            actions = [r for d in docs for r in d["corporate_actions"]]
            retry = [r for d in docs for r in d["cash_retry_evidence"]]
            assert len({r["date"] for r in nav}) == len(nav)
            reference = Path(arm["bundle"]) / "artifacts"
            end = protocol["rehearsal"]["end"]
            expected_fills = [json.loads(x) for x in (reference / "fills.jsonl").read_text().splitlines() if json.loads(x)["timestamp"][:10] <= end]
            assert fills == expected_fills
            assert actions == [r for r in read(reference / "corporate_action_journal.json") if r["processed_session"] <= end]
            assert retry == [r for r in read(reference / "cash_rebalance_retry.json") if r["date"] <= end]
            expected_nav = pd.read_csv(reference / "equity.csv").query("timestamp <= @end")
            assert len(expected_nav) == len(nav)
            assert np.allclose(expected_nav["equity"], [r["equity"] for r in nav], rtol=0, atol=1e-6)
            assert account["account_state"] == docs[-1]["end_state"]
            splits = [r for r in actions if r["symbol"] == "NVDA.US" and r["kind"] == "split"]
            dividends = [r for r in actions if r["kind"] == "dividend" and r["held_size"] > 0]
            assert splits and splits[0]["held_size"] > 0 and dividends
            covered = [s for s in arm["steps"] if s["pending_cash_intents"]]
            assert covered
            ledgers.append({"policy": arm["policy"], "ledger": arm["ledger"], "revisions": len(steps),
                "unique_nav_rows": len(nav), "fills_checked_exact": len(fills), "actions_checked_exact": len(actions),
                "retry_journal_rows_checked_exact": len(retry), "held_dividend_events": len(dividends),
                "held_NVDA_split": splits, "pending_intent_cutoff_count": len(covered),
                "max_nav_error": max(s["max_nav_error"] for s in arm["steps"]),
                "max_cash_error": max(s["max_cash_error"] for s in arm["steps"])})
    validations = HERE / "runtime/validation"
    for file in ["test_receipt_v2.json", "default_account_loader_receipt.json"]:
        receipt = read(validations / file)
        assert receipt["exit_code"] == 0
        log = "regression_v2.log" if file == "test_receipt_v2.json" else "default_account_loader.log"
        assert sha(validations / log) == receipt["log_sha256"]
    result = {"status": "pass", "finite_cases": len(pairs), "actual_benches": len(pairs),
        "financial_artifacts_per_case": len(protocol["financial_parity_files"]), "pairs": pairs, "historical_ledgers": ledgers,
        "independent_forward_validation": False, "new_strategy_return_claim": False,
        "orders_sent": 0, "services_changed": 0, "verification_source_sha256": sha(__file__)}
    save(HERE / "results.json", result)
    print("PASS", len(pairs), "actual benches with128 identical financial files;2 restarted historical ledgers checked fromSQLite")


if __name__ == "__main__":
    main()
