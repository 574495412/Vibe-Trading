"""Freeze HK 2x2 mechanism study after excluding verified unchanged US traces."""

from datetime import datetime, timezone
from pathlib import Path
import os
import yaml

from common import HERE, ROOT, read, save, sha

v8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
old = read(v8 / "protocol_v3.json")
assert not (HERE / "protocol.json").exists()
for name in [
    v8.name,
    "crypto_equity_liquidity_20261110_v9",
    "crypto_equity_native_replay_20261110_v10",
    "crypto_equity_feasibility_20261110_v11",
    "crypto_equity_direction_20261110_v12",
    "crypto_equity_stepped_profit_20261110_v13",
]:
    for f, d in read(HERE.parent / name / "completion.json")["evidence_hashes"].items():
        assert sha(f) == d, f
trace = read(HERE / "us_trace_audit.json")
assert trace["all8cases_unchanged"] and len(trace["cases"]) == 8
assert trace["financial_backtests_executed"] == 0
rows = read(v8 / "results.json")["accounts"]
parents = [r for r in rows if r["market"] == "HK" and r["policy"] == "off"]
assert len(parents) == 8
v11 = read(HERE.parent / "crypto_equity_feasibility_20261110_v11/results.json")["accounts"]
replicated = [r for r in v11 if r["policy"] == "on"]
assert len(replicated) == 8
inputs = HERE / "runtime/inputs_v1"
inputs.mkdir(parents=True, exist_ok=False)
paths = {}
for parent in parents:
    for source in yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]:
        if source["path"] not in paths:
            target = inputs / (sha(source["path"]) + "_" + Path(source["path"]).name)
            if target.exists():
                assert sha(target) == sha(source["path"])
            else:
                os.link(source["path"], target)
            paths[source["path"]] = str(target)
save(
    inputs / "prepared.json",
    {"path_map": paths, "input_hashes": {f: sha(f) for f in paths.values()}, "original_input_bytes_unchanged": True},
)
save(HERE / "preparation.json", {"prepared_sha256": sha(inputs / "prepared.json")})
known = old["known_candidates"] + rows
for name in [
    "crypto_equity_feasibility_20261110_v11",
    "crypto_equity_direction_20261110_v12",
    "crypto_equity_stepped_profit_20261110_v13",
]:
    known += read(HERE.parent / name / "results.json")["accounts"]
p = {
    k: old[k]
    for k in ["costs", "claim_cases", "campaign_gate", "monthly_gate", "metric_preference", "protected_hashes"]
}
p.update(
    schema="crypto-equity-rank-buffer.v14",
    frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    windows={"HK": old["windows"]["HK"]},
    methods=["off", "buffer", "feasible", "combined"],
    expected_accounts=32,
    parents=parents,
    known_candidates=known,
    replicated_feasibility_controls=replicated,
    budget=0.8,
    financial_parity_files=old["financial_parity_files"] + ["campaigns.json"],
    roles={
        "off": "originalparentcontrol",
        "feasible": "known_v11_replication_control",
        "buffer": "newrankbuffercandidate",
        "combined": "newfactorialcandidate",
    },
    owner={
        "version": "0.1.18",
        "native": "hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench;existing timed actual-holdings interface and existing EntryFeasibilityMixin",
        "local": "self-contained generated rank-buffer signal policy;no new engine,factor or data values",
    },
    rules="HK same10core+2800 data,monthly3slots80%,wholelots,fees/slippage,previousvolume.001,T2,actions,TTL5. off exactparent;feasible exactv11minimum-native-lot-planning and fewerfixedslots. buffer: newnames only fromtopK aftersamepositive eligibility;keepactualeligibleincumbents untilrank>2K,thenatmost1electivereplacement byavailableunheldtopK;forcedineligibility unlimited;fillmissingfixedslots;unusedcashnotredistributed. combined: samebuffer appliedafterunchangednativefeasibility scorefilter,eligibleheldexempt. No ADX,direction,profitguard,DCA ornewalpha. Primaryacceptancecomparesoff andallknownfrontier;combined-feasible isseparatecomponentattribution. No parameterfit afteroutcomes.",
    exit_rank_multiplier=2,
    new_factors=0,
    factor_calls=0,
    new_account_outcomes_seen=0,
    US_scope={
        "all8native_observed_selector_traces_unchanged": True,
        "financial_accounts_not_duplicated": 16,
        "observed_decisions": sum(r["decision_count"] for r in trace["cases"]),
        "new_return_claim": False,
        "goal_scope_preserved": "No new US benefit under this fixed mechanism;previousUS candidate not independently validated",
    },
    source_audit_sha256=sha(HERE / "source_audit.json"),
    us_trace_sha256=sha(HERE / "us_trace_audit.json"),
    limitations=old["limitations"]
    + [
        "Crypto sample separate RSI admission/exit is a concept,not a profitablestrategy or rank2K sourceparameter",
        "2Kstockexitband is a localfixedhypothesis afterobservedpastlosses;not parameteroptimized or independentOOS",
        "Buffer maydelaynecessaryexits andincreaseconcentration/drawdown;feasiblecombined changesactualbookexposure",
        "UStrace checks observedactualnativeholdings/targets,no newfinancialaccount;not counted as8newbacktests",
    ],
    parent_completion_sha256=sha(v8 / "completion.json"),
)
files = [
    Path(f)
    for f in read(HERE.parent / "crypto_equity_stepped_profit_20261110_v13/protocol.json")["source_hashes"]
    if f.startswith(str(ROOT / "agent/backtest"))
]
files += [
    ROOT / f
    for f in [
        "agent/tests/test_crypto_equity_rank_buffer.py",
        "agent/src/tools/backtest_tool.py",
        "agent/src/tools/autopilot_tool.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]
]
files += [
    HERE / f
    for f in [
        "common.py",
        "build_signal.py",
        "us_trace_audit.py",
        "freeze.py",
        "preflight.py",
        "run_native.py",
        "verify.py",
        "target_audit.py",
        "decide.py",
        "source_audit.json",
        "us_trace_audit.json",
        "prior_churn_diagnostic.json",
    ]
]
files += [Path(r["run_dir"]) / "code/signal_engine.py" for r in parents]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = read(inputs / "prepared.json")["input_hashes"]
audit = read(HERE / "source_audit.json")
source = audit["crypto_owner"]["source"]
assert sha(source) == audit["crypto_owner"]["sha256"]
p["source_learning"] = {source: sha(source)}
for f, d in {**p["source_hashes"], **p["source_learning"], **p["protected_hashes"]}.items():
    assert sha(f) == d, f
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE / "protocol.json", p)
save(
    HERE / "freeze_receipt.json",
    {
        "protocol_sha256": sha(HERE / "protocol.json"),
        "fresh_HK_native_accounts": 32,
        "new_policy_candidate_cases": 16,
        "original_controls": 8,
        "known_feasibility_replications": 8,
        "US_trace_cases": 8,
        "US_new_backtests": 0,
        "new_account_outcomes_seen": 0,
        "parameters_optimized": False,
    },
)
print("FROZEN32HK factorialaccounts;8 unchangedUStraces not counted asnewbacktests")
