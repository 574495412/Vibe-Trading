"""Freeze one local HK liquidity-admission hypothesis before new outcomes."""

from datetime import datetime, timezone
from pathlib import Path
import yaml

from common import HERE, ROOT, read, save, sha

V8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
old = read(V8 / "protocol_v3.json")
assert not (HERE / "protocol.json").exists()
for f, digest in {**old["source_hashes"], **old["protected_hashes"], **read(V8 / "completion.json")["evidence_hashes"]}.items():
    assert sha(f) == digest, f
rows = read(V8 / "results.json")["accounts"]
parents = [r for r in rows if r["market"] == "HK" and r["policy"] == "off"]
raw = {}
for parent in parents:
    for source in yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]:
        raw[source["path"]] = sha(source["path"])
p = {k: old[k] for k in ["costs", "claim_cases", "financial_parity_files", "campaign_gate", "monthly_gate", "metric_preference", "protected_hashes"]}
p.update(schema="crypto-equity-liquidity.v9", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    windows={"HK": old["windows"]["HK"]}, methods=["off", "on"], expected_accounts=16,
    parents=parents, known_candidates=old["known_candidates"] + rows,
    preserved_US_candidate=[r for r in rows if r["market"] == "US" and r["policy"] == "on"],
    owner={"version": "0.1.18", "native": "Registry/factor_analysis -> hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench",
        "local": "HK typical-price-volume proxy and top5 entrygate;ported gtja191_132 reused via nativeRegistry,no new factorzoo or engine code"},
    rules="HK unchanged10-core pool,monthlyactualhelddrop1,3slots80%,fees/lots/actions/volume .001/TTL5. On: newnames must be top5of10 by previous completed venue-session native20-session mean proxyamount=(high+low+close)/3*volume. Existingeligibleholdings exempt. At most1electivereplacement;unusedfixedslot budgets remaincash. No newliquidityexit;ADX/profitguard off. Nativependingbuyintents remainTTL5 fromscheduled admission,notdailyregated.",
    factor={"id": "gtja191_132", "formula": "mean(amount,20)", "amount": "HKD typicalprice*reportedsharevolume proxy,not actual tradedamount",
        "native_original_universe": "equity_cn", "local_application_universe": "equity_hk", "new_registry_entry": False,
        "diagnostic_horizons": [5,21], "factor_calls": 4,
        "conditional_account_tests": "predeclared regardless rawfactor gate;no sign/window/numberassets optimization"},
    source_audit_sha256=sha(HERE / "source_audit.json"),
    independence_audit_sha256=sha(HERE / "independence_audit.json"),
    addition_diagnostic_sha256=sha(HERE / "addition_diagnostic.json"),
    limitations=old["limitations"] + ["Crypto VolumePairList supports_backtesting NO and doesnot establishprofit edge",
        "Stock20-session/top5of10 arelocalfixedhypothesis,not crypto24h/top80 exactreplication",
        "Typical-price*volume isproxyHKDvalue,not exchange-certifiedturnover;original quote/volume source limitations persist",
        "No current prospectivefillproof forADXcandidate;OctNov historicalpreflight not independentOOS"],
    parent_completion_sha256=sha(V8 / "completion.json"), parent_protocol_sha256=sha(V8 / "protocol_v3.json"),
    raw_input_hashes=raw)
files = [Path(f) for f in old["source_hashes"] if str(f).startswith(str(ROOT / "agent/backtest"))]
files += [ROOT / f for f in ["agent/src/factors/registry.py", "agent/src/factors/base.py",
    "agent/src/factors/zoo/gtja191/alpha_132.py", "agent/src/factors/horizon_research.py",
    "agent/src/tools/factor_analysis_tool.py", "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py",
    "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md",
    "agent/tests/test_crypto_equity_liquidity.py"]]
files += [HERE / f for f in ["common.py", "liquidity.py", "hk_signal.py", "prepare.py", "preflight.py",
    "freeze.py", "run_native.py", "source_audit.json", "addition_diagnostic.json", "independence_audit.json"]]
p["source_hashes"] = {str(f): sha(f) for f in files}
source = Path(read(HERE / "source_audit.json")["crypto_owner"]["source"])
p["source_learning"] = {str(source): sha(source)}
for f, digest in {**p["source_hashes"], **p["source_learning"]}.items():
    target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE / "protocol.json", p)
save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"),
    "new_liquidity_factor_outcomes_seen": 0, "new_liquidity_account_outcomes_seen": 0,
    "fresh_native_accounts": 16, "fresh_off_controls": 8, "factor_calls": 4,
    "parameters_optimized": False, "old_US_candidate_or_old_results_changed": False})
print("FROZEN16HKnative+4factoranalysis;0newoutcomesseen")
