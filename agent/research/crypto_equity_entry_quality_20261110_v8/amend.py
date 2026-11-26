"""Preserve technical failures and freeze the unchanged financial hypothesis v2."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha

assert not (HERE / "protocol_v2.json").exists()
p = read(HERE / "protocol.json")
preparation = read(HERE / "preparation.json")
assert sha(HERE / "runtime/inputs_v1/prepared.json") == preparation["prepared_sha256"]
preflight = read(HERE / "native_loader_preflight.json")
assert len(preflight) == 4 and all(x["native_generate_passed"] for x in preflight)
out = HERE / "runtime/accounts_v1"
failures = []
unstarted = []
with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
    assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0] == 0
for run in sorted((out / "runs").iterdir()):
    if not (run / "state.json").exists():
        assert not (run / "artifacts/equity.csv").exists() and not (run / "backtest_tool_receipt.json").exists()
        unstarted.append({"run_dir": str(run), "status": "configured_not_executed",
            "artifact_id": read(run / "config.json").get("artifact_id"), "recorded_benches": 0})
        continue
    state = read(run / "state.json")
    receipt = read(run / "backtest_tool_receipt.json")
    assert state["status"] == "failed" and receipt["status"] == "error"
    assert "AttributeError" in receipt["stderr"] and "entry_adx14" in receipt["stderr"]
    assert not (run / "artifacts/equity.csv").exists()
    failures.append({"run_dir": str(run), "status": "failed_before_signal_generation",
        "artifact_id": read(run / "config.json")["artifact_id"],
        "receipt_sha256": sha(run / "backtest_tool_receipt.json"), "recorded_benches": 0})
assert failures
save(HERE / "technical_failures.json", {"accounts": failures, "unstarted": unstarted, "actual_benches": 0,
    "reason": "CSVfeature omitted from explicit native data-bridge mapping;stopped supervisor after verified repeat errors",
    "financial_evidence": "UNKNOWN/noNAV", "retained_original_protocol_sha256": sha(HERE / "protocol.json"),
    "orphaned_account_rows": len(failures) - len(read(out / "accounts.json")),
    "recovered_all_run_receipts": True})
p["schema"] = "crypto-equity-entry-quality.v8.2"
p["previous_protocol_sha256"] = sha(HERE / "protocol.json")
p["frozen_at_utc"] = datetime.now(timezone.utc).isoformat()
p["technical_revision"] = {
    "data_bridge": "Explicitly map entry_adx14 to native loader,without changing existing columns",
    "clock": "Reindex features on all observed venue sessions before lagging,never shift over an asset's dropped price gaps",
    "rules_threshold_prices_costs_windows_unchanged": True,
    "new_factor_outcomes_already_seen": 8, "candidate_financial_outcomes_seen": 0,
    "native_loader_preflight_sha256": sha(HERE / "native_loader_preflight.json"),
    "failure_manifest_sha256": sha(HERE / "technical_failures.json")}
for f in p["source_hashes"]:
    actual = sha(f)
    if actual != p["source_hashes"][f]:
        assert Path(f).name in {"run_native.py", "us_signal.py", "hk_signal.py", "test_crypto_equity_entry_quality.py"}, f
        p["source_hashes"][f] = actual
for f in [HERE / "preflight.py", HERE / "amend.py", HERE / "native_loader_preflight.json"]:
    p["source_hashes"][str(f)] = sha(f)
for f, digest in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(f).name)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
for f, d in {**p["protected_hashes"], **p["raw_input_hashes"], **p["source_learning"]}.items():
    assert sha(f) == d, f
save(HERE / "protocol_v2.json", p)
save(HERE / "freeze_receipt_v2.json", {"protocol_sha256": sha(HERE / "protocol_v2.json"),
    "fresh_accounts": 32, "new_factor_outcomes_seen": 8, "candidate_financial_outcomes_seen": 0,
    "original_failed_runs_retained": len(failures), "hypothesis_retuned": False})
print("FROZENv2", len(failures), "originaltechnicalfailures;0candidatefinancialoutcomes")
