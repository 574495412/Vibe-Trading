"""Freeze raw signed direction and two fixed entry policies before new outcomes."""

from datetime import datetime, timezone
from pathlib import Path
import yaml

from common import HERE, ROOT, read, save, sha

v8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
v11 = HERE.parent / "crypto_equity_feasibility_20261110_v11"
old = read(v8 / "protocol_v3.json")
assert not (HERE / "protocol.json").exists()
for name in [v8.name,"crypto_equity_liquidity_20261110_v9","crypto_equity_native_replay_20261110_v10",v11.name]:
    for f,d in read(HERE.parent / name / "completion.json")["evidence_hashes"].items():
        assert sha(f)==d,f
rows=read(v8 / "results.json")["accounts"]
parents=[r for r in rows if r["market"]=="HK" and r["policy"]=="off"]
assert len(parents)==8
raw={}
for row in parents:
    for source in yaml.safe_load((Path(row["run_dir"])/"data_bridge.yaml").read_text())["sources"]:
        raw[source["path"]]=sha(source["path"])
p={k:old[k] for k in ["costs","claim_cases","campaign_gate","monthly_gate","metric_preference","protected_hashes"]}
p.update(schema="crypto-equity-signed-direction.v12",frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    windows={"HK":old["windows"]["HK"]},methods=["off","direction","joint"],expected_accounts=24,
    parents=parents,financial_parity_files=old["financial_parity_files"]+["campaigns.json"],
    known_candidates=old["known_candidates"]+rows+read(v11 / "results.json")["accounts"]+
        read(HERE.parent / "crypto_equity_liquidity_20261110_v9/results.json")["accounts"],
    owner={"version":"0.1.18","native":"Registry/factor_analysis then hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench",
        "local":"new research signed directional factor,Python Wilder implementation and conditional timed holdings selector;no new execution engine"},
    factor={"id":"core_equity_directional_balance_14","formula":"PLUS_DI14-MINUS_DI14","period":14,"formation_observations":15,
        "stage":"research","label_horizons":[5,21],"factor_calls":4,"direction_threshold":0,
        "raw_gate":"IC>.03,IR>.5,positive>.55;nonoverlapping labels andnative5groups",
        "dedup_comparators":["native_adx14","native_gtja191_172","parent_riskadj_score"],
        "dedup_limit_abs_mean_cross_section_pearson":.99,
        "basis":"same-session nominal high/close and low/close times causal economic total-return close,as priorADX;not executable prices",
        "gaps":"keep complete venue clock;restart15observations;no forwardfill"},
    rules="Same original10HK+2800 data/monthlyactualhelddrop1/3slots80%/nativefees,lots,volume.001,actions,T2,TTL5. Off exactparent. direction: newadmission requires priorcompleted venue-session DIplus14-DIminus14>0. joint: same pluspriorADX14>=25. Actualeligibleheld names exempt;max1electivereplacement;fewer names keep.8/3 fixedslotweights andcash;no directionorADXexit. No minlotfeasibility,liquidity,profitguard orDCA. Nativependingbuyintents persistperoriginalTTL5,no dailyregating. Both conditional accounts predeclared regardlessrawfactor diagnostic gate,no validalpha claim ifrawgatefails.",
    source_audit_sha256=sha(HERE / "source_audit.json"),prior_rank_diagnostic_sha256=sha(HERE / "prior_rank_diagnostic.json"),
    limitations=old["limitations"]+["NFI examinedsourcecomponent isexperimental;not fullNFI composite orprofit validation",
        "4h direction alone ported to14equitysessions;NFI ADXcross20/48 andother conditions notported;jointretainspriorstockADX25",
        "Prior selectedlongmomentum negativeonly2/207fullslots,1/99replayslots;notestablishedasdominantfailurecause",
        "Two fixed variants tested aftermanyknownoutcomes;not newindependentOOS or parameteroptimization",
        "Additional v11 candidate return frontier is retained even though its campaign win failed"],
    parent_completion_sha256=sha(v8 / "completion.json"),new_account_outcomes_seen=0,new_factor_outcomes_seen=0,
    raw_input_hashes=raw)
files=[Path(f) for f in read(v11 / "protocol.json")["source_hashes"] if f.startswith(str(ROOT / "agent/backtest"))]
files += [ROOT/f for f in ["agent/src/factors/session_directional.py","agent/src/factors/zoo/core/equity_directional_balance_14.py",
    "agent/src/factors/session_trend.py","agent/src/factors/zoo/core/equity_adx_14.py","agent/src/factors/registry.py",
    "agent/src/factors/horizon_research.py","agent/src/tools/factor_analysis_tool.py","agent/src/tools/backtest_tool.py",
    "agent/src/tools/autopilot_tool.py","agent/src/skills/factor-research/SKILL.md","agent/src/skills/strategy-dev-manager/SKILL.md",
    "agent/tests/factors/test_session_directional.py","agent/tests/factors/test_core_registry.py",
    "agent/tests/test_crypto_equity_direction.py","agent/tests/data/directional14_talib_reference.json"]]
files += [HERE/f for f in ["common.py","build_signal.py","make_reference.py","freeze.py","prepare.py","preflight.py",
    "register_factors.py","run_native.py","verify.py","target_audit.py","decide.py","source_audit.json","prior_rank_diagnostic.json"]]
files += [Path(r["run_dir"])/"code/signal_engine.py" for r in parents]
p["source_hashes"]={str(f):sha(f) for f in files}
audit=read(HERE/"source_audit.json")
paths=[audit["crypto_owner"]["source"],*audit["numerical_owner"]["local_snapshots"]]
p["source_learning"]={f:sha(f) for f in paths}
for f,d in {**p["source_hashes"],**p["source_learning"],**p["protected_hashes"]}.items():
    assert sha(f)==d,f
    target=HERE/"runtime/frozen_sources"/(d+"_"+Path(f).name)
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
save(HERE/"protocol.json",p)
save(HERE/"freeze_receipt.json",{"protocol_sha256":sha(HERE/"protocol.json"),"new_factor_outcomes_seen":0,
    "new_account_outcomes_seen":0,"fresh_native_accounts":24,"fresh_off_controls":8,"factor_calls":4,
    "predeclared_variants":2,"parameters_optimized":False,"independent_oos":False})
print("FROZEN24HK native+4factoranalysis;0newfactor/accountoutcomes")
