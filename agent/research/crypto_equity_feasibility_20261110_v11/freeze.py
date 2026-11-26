"""Freeze one native feasibility mechanism before any new account outcomes."""

from datetime import datetime, timezone
from pathlib import Path
import os
import yaml

from common import HERE, ROOT, read, save, sha

v8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
old = read(v8 / "protocol_v3.json")
assert not (HERE / "protocol.json").exists()
for name in [v8.name, "crypto_equity_liquidity_20261110_v9", "crypto_equity_native_replay_20261110_v10"]:
    for f, d in read(HERE.parent / name / "completion.json")["evidence_hashes"].items():
        assert sha(f) == d, f
rows = read(v8 / "results.json")["accounts"]
parents = [r for r in rows if r["market"] == "HK" and r["policy"] == "off"]
assert len(parents) == 8
prior = read(HERE / "prior_source_receipt.json")
assert sha(prior["snapshot"]) == prior["sha256"]
inputs = HERE / "runtime/inputs_v2"
inputs.mkdir(parents=True, exist_ok=False)
paths = {}
for row in parents:
    for s in yaml.safe_load((Path(row["run_dir"]) / "data_bridge.yaml").read_text())["sources"]:
        if s["path"] not in paths:
            target = inputs / (sha(s["path"]) + "_" + Path(s["path"]).name)
            if target.exists():
                assert sha(target) == sha(s["path"])
            else:
                os.link(s["path"], target)
            paths[s["path"]] = str(target)
save(inputs / "prepared.json", {"path_map": paths, "input_hashes": {f: sha(f) for f in paths.values()},
    "original_input_bytes_unchanged": True, "new_factor_values": False})
save(HERE / "preparation.json", {"prepared_sha256": sha(inputs / "prepared.json")})
p = {k: old[k] for k in ["costs", "claim_cases", "campaign_gate", "monthly_gate", "metric_preference", "protected_hashes"]}
p.update(schema="crypto-equity-native-feasibility.v11", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    windows={"HK": old["windows"]["HK"]}, methods=["off", "on"], expected_accounts=16, parents=parents,
    known_candidates=old["known_candidates"] + rows + read(HERE.parent / "crypto_equity_liquidity_20261110_v9/results.json")["accounts"],
    financial_parity_files=old["financial_parity_files"] + ["campaigns.json"],
    owner={"version": "0.1.18", "native": "hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench;native GlobalEquityEngine order planning and execution",
        "local": "EntryFeasibilityMixin;fixed slot .8/3 session-open entry feasibility;parent alpha unchanged"},
    rules="HK original10 plus2800 data,monthly actual-held max1 elective replacement,3slots80%,original fees/lots/actions/previousvolume .001/TTL5. On: before selector, use native _plan_open_order at executable session open with .8/3 book-equity notional and native lots/slippage. Unheld positive-score names with no native plan get zero selection score;eligible held names exempt. Same score ordering. Fewer than3 feasible names retain fixedslot weights and unspentcash;do not liquidate otherwise eligible incumbents for missing slots. No feasibility exit,ADX/profitguard/liquidity off. Native later cash-fit,capacity,fees,datedsaleproceeds,TTL5 remain binding;no same-day proceeds reuse or daily regating of old buy intents.",
    parent_completion_sha256=sha(v8 / "completion.json"), source_audit_sha256=sha(HERE / "source_audit.json"),
    limitations=old["limitations"] + ["New policy is an execution feasibility adaptation,not a new registered predictive factor or inherited crypto profit edge",
        "Entry feasibility uses the session open when native orders execute;it is not a prior-close sealed selection",
        "No new factor thresholds,ranking,portfolio budget,cost,capacity or settlement optimization",
        "Known prior history and large search family remain selection risk;no independent OOS"],
    prospective_orders_authorized=False, new_account_outcomes_observed=0)
files = [Path(f) for f in old["source_hashes"] if f.startswith(str(ROOT / "agent/backtest"))]
files += [ROOT / f for f in ["agent/backtest/engines/entry_feasibility.py", "agent/backtest/loaders/local_loader.py",
    "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py", "agent/tests/test_entry_feasibility.py",
    "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
files += [HERE / f for f in ["common.py", "build_signal.py", "freeze.py", "run_native.py", "verify.py", "target_audit.py",
    "decide.py", "source_audit.json", "prior_source_receipt.json", "preparation_failure.json"]]
files += [Path(r["run_dir"]) / "code/signal_engine.py" for r in parents]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = read(inputs / "prepared.json")["input_hashes"]
p["source_learning"] = {f: sha(f) for f in read(HERE / "source_audit.json")["crypto_owner"]["files"]}
for f, d in {**p["source_hashes"], **p["source_learning"], **p["protected_hashes"]}.items():
    assert sha(f) == d, f
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE / "protocol.json", p)
save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"),
    "new_account_outcomes_observed": 0, "factor_calls": 0, "new_factors": 0,
    "reused_parent_factor_evidence": True, "fresh_native_accounts": 16, "fresh_off_controls": 8,
    "parameters_optimized": False, "independent_oos": False})
print("FROZEN16HK native cases;no new input values/factors;0newfinancialoutcomes")
