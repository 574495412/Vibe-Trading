"""Seal missing generated-default fix without financial-result or rule tuning."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha

assert not (HERE / "protocol_v3.json").exists()
p = read(HERE / "protocol_v2.json")
checks = read(HERE / "native_loader_preflight_v3.json")
assert len(checks) == 4 and all(x["native_generate_passed"] for x in checks)
out = HERE / "runtime/accounts_v2"
failed, unstarted = [], []
with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
    assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0] == 0
for run in sorted((out / "runs").iterdir()):
    assert not (run / "artifacts/equity.csv").exists()
    if not (run / "state.json").exists():
        assert not (run / "backtest_tool_receipt.json").exists()
        unstarted.append({"run_dir": str(run), "status": "configured_not_executed",
            "artifact_id": read(run / "config.json").get("artifact_id"), "recorded_benches": 0})
        continue
    state, receipt = read(run / "state.json"), read(run / "backtest_tool_receipt.json")
    assert state["status"] == "failed" and receipt["status"] == "error"
    assert "NameError" in receipt["stderr"] and "ENTRY_QUALITY" in receipt["stderr"]
    failed.append({"run_dir": str(run), "artifact_id": read(run / "config.json")["artifact_id"],
        "status": "failed_before_first_selection", "receipt_sha256": sha(run / "backtest_tool_receipt.json"),
        "recorded_benches": 0})
assert failed
save(HERE / "technical_failures_v2.json", {"accounts": failed, "unstarted": unstarted,
    "actual_benches": 0, "financial_evidence": "UNKNOWN/noNAV",
    "reason": "Generated template omitted default ENTRY_QUALITY declaration;test/preflight had manually set it and concealed absence",
    "correction": "Explicit default in bothtemplates;exactlyone default required before creating any account;preflight compiles exact generated on/off source and calls scheduled selection",
    "rules_threshold_factors_prices_costs_windows_unchanged": True,
    "original_protocol_sha256": sha(HERE / "protocol_v2.json")})
p["schema"] = "crypto-equity-entry-quality.v8.3"
p["previous_protocol_sha256"] = sha(HERE / "protocol_v2.json")
p["frozen_at_utc"] = datetime.now(timezone.utc).isoformat()
p["technical_revision_v3"] = {"only_change": "Explicit generated default switch plus exact-generated-source preflight",
    "new_candidate_financial_outcomes_seen": 0, "factor_results_seen": 8,
    "failure_manifest_sha256": sha(HERE / "technical_failures_v2.json"),
    "native_loader_preflight_sha256": sha(HERE / "native_loader_preflight_v3.json"),
    "no_financial_hypothesis_retuning": True}
allowed = {"run_native.py", "preflight.py", "us_signal.py", "hk_signal.py", "test_crypto_equity_entry_quality.py"}
for f, old in list(p["source_hashes"].items()):
    digest = sha(f)
    if digest != old:
        assert Path(f).name in allowed, f
        p["source_hashes"][f] = digest
for f in [HERE / "amend_v3.py", HERE / "native_loader_preflight_v3.json"]:
    p["source_hashes"][str(f)] = sha(f)
for f, digest in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(f).name)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
for f, d in {**p["protected_hashes"], **p["raw_input_hashes"], **p["source_learning"]}.items():
    assert sha(f) == d, f
save(HERE / "protocol_v3.json", p)
save(HERE / "freeze_receipt_v3.json", {"protocol_sha256": sha(HERE / "protocol_v3.json"),
    "candidate_financial_outcomes_seen": 0, "factor_outcomes_seen": 8,
    "fresh_accounts": 32, "threshold_or_rule_optimization": False,
    "previous_run_failures_preserved": len(failed) + len(read(HERE / "technical_failures.json")["accounts"])})
print("FROZENv3;0candidatefinancialoutcomes;allpreviousfailuresretained")
