"""Freeze native replay verification, not a new profit-seeking candidate search."""

from datetime import datetime, timezone
from pathlib import Path
import os
import yaml

from common import HERE, ROOT, read, save, sha

V8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
V9 = HERE.parent / "crypto_equity_liquidity_20261110_v9"
old = read(V8 / "protocol_v3.json")
assert not (HERE / "protocol.json").exists()
for f, d in read(V9 / "completion.json")["evidence_hashes"].items():
    assert sha(f) == d, f
for f, d in read(V8 / "completion.json")["evidence_hashes"].items():
    assert sha(f) == d, f
prior = read(HERE / "prior_source_receipt.json")
for f, entry in prior.items():
    assert sha(entry["snapshot"]) == entry["sha256"], f
rows = read(V8 / "results.json")["accounts"]
parents = [r for r in rows if r["market"] == "US"]
assert len(parents) == 16
inputs = HERE / "runtime/inputs_v1"
inputs.mkdir(parents=True, exist_ok=False)
paths = {}
for r in parents:
    for s in yaml.safe_load((Path(r["run_dir"]) / "data_bridge.yaml").read_text())["sources"]:
        if s["path"] not in paths:
            target = inputs / Path(s["path"]).name
            assert not target.exists()
            os.link(s["path"], target)
            paths[s["path"]] = str(target)
save(inputs / "prepared.json", {"path_map": paths, "input_hashes": {f: sha(f) for f in paths.values()},
    "no_new_factor_or_input_values": True})
save(HERE / "preparation.json", {"prepared_sha256": sha(inputs / "prepared.json"), "all_original_input_bytes_identical": True})
p = {k: old[k] for k in ["windows", "costs", "claim_cases", "financial_parity_files", "protected_hashes"]}
p.update(schema="crypto-equity-native-replay.v10", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    owner={"version": "0.1.18", "native": "same hypothesis/config/scaffold/SignalEngine/backtest/link/actual SQLite bench; PaperAccounts callable seam delegates execution to GlobalEquityEngine",
        "local": "opt-in continuing execution;explicit local-loader config path;new native next-open replay adapter"},
    windows={"US": old["windows"]["US"]}, parents=parents, expected_accounts=16,
    financial_parity_files=old["financial_parity_files"] + ["campaigns.json"],
    rules="Exact16 priorUS strategy/config/cost/claim/window cases copied;default finite backtest must preserve8 financial artifacts byte-for-byte. Historical PaperAccounts rehearsal reconstructs native continuing prefixes with immutable model/input/financial history. No new factors,thresholds,portfolio policies,forwarddata,orders or deployments.",
    parent_completion_sha256=sha(V8 / "completion.json"),
    prior_source_receipt_sha256=sha(HERE / "prior_source_receipt.json"),
    evidence_role="Engineering replay correctness and unchanged historical performance;not independent forward profitability",
    rehearsal={"market": "US", "window": "full", "cost": "standard", "claim": "gross", "policies": ["off", "on"],
        "start": "2023-04-03", "end": "2024-08-30",
        "boundary_rule": "first session;first pre-T1 and first post-T1 retry birth in each arm plus next1 and4 observed sessions;Jun7/10/11 NVDA split boundaries;finalAug30. Union of both arms. Event coverage from already observed native journals,not return optimization.",
        "scope": "historical_engineering_rehearsal", "separate_test_ledger_required": True,
        "restart_each_advance": True, "match_all_native_fills_cash_NAV_and_monthlytargets": True,
        "corruption_tests": "synthetic unit fixtures test oldfeatures,cash,pendingintents,fee/model changes and stale revisions"},
    limitations=old["limitations"] + ["This engineering rehearsal doesnot produce independent forward profit evidence",
        "New adapter is not the default CLI/Web close matcher or automatic strategy deployment",
        "Prospective data admission,sealed-before-open decisions,newcorporatechild universe,observation andauthorization remain separate requirements",
        "First real-data development smoke already observed1session/9fills;thisisnot a blind newfinancial experiment"],
    source_preservation="Previous finite source bytes retained alongside old frozen source archives;only localnative interfaces extended")
source_files = [ROOT / f for f in ["agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
    "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/cash_rebalance_retry.py",
    "agent/backtest/engines/equity_profit_guard.py", "agent/backtest/loaders/local_loader.py",
    "agent/backtest/models.py", "agent/backtest/campaigns.py", "agent/backtest/metrics.py",
    "agent/src/tools/paper_trade/native_next_open.py", "agent/src/tools/paper_trade/accounts.py",
    "agent/src/tools/paper_trade/README.md", "agent/tests/test_native_next_open.py",
    "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py",
    "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
source_files += [HERE / f for f in ["common.py", "freeze.py", "run_native.py", "rehearse.py", "prior_source_receipt.json"]]
for r in parents:
    source_files.append(Path(r["run_dir"]) / "code/signal_engine.py")
p["source_hashes"] = {str(f): sha(f) for f in source_files}
p["input_hashes"] = read(inputs / "prepared.json")["input_hashes"]
for f, d in {**p["source_hashes"], **p["protected_hashes"]}.items():
    assert sha(f) == d, f
for f, d in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE / "protocol.json", p)
save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"),
    "default_path_cases":16,"new_strategy_financial_policy":False,"independent_oos":False,
    "source_historical_results_known":True,"development_smoke_sessions":1})
print("FROZEN16finite-parity cases plus two-arm native historical replay")
