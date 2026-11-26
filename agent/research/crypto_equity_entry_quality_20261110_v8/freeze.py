"""Freeze ADX>=25 entry-only admission before factor and account outcomes."""

from datetime import datetime, timezone
from pathlib import Path

from common import HERE, ROOT, read, save, sha

V7 = HERE.parent / "crypto_equity_profit_protect_20261110_v7"
old = read(V7 / "protocol.json")
assert not (HERE / "protocol.json").exists()
for file, digest in read(V7 / "completion.json")["evidence_hashes"].items():
    assert sha(file) == digest, file
rows = read(V7 / "results.json")["accounts"]
parents = [r for r in rows if r["policy"] == "off"]
assert len(parents) == 16
p = {k: old[k] for k in ["windows", "costs", "claim_cases", "financial_parity_files", "protected_hashes",
    "campaign_gate", "monthly_gate", "metric_preference"]}
p.update(schema="crypto-equity-entry-quality.v8", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    methods=["off", "on"], expected_accounts=32, factor_calls=8,
    owner={"version": "0.1.18", "native": "Registry/factor_analysis -> hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench",
        "local": "new research ADX factor, Python Wilder implementation, timestamped actual-holdings selector;not upstream features"},
    rules="Same fixed pools/alphas/monthlydrop1/equalweight US10/100%,HK3/80%,TTL5,fees,cash,volume/actions. On: only new admission requires previous completed session ADX14>=25;eligible actualheld names exempt;no ADX exit. At most1elective replacement;fewer eligible names leave fixed per-slot budget as cash, no upsizing or forced liquidation. Off: exact prior selector. Profitguard staysFalse in both arms.",
    source_semantics="Donchian20ADX25 is a local Freqtrade variant using TA-Lib daily ADX14>=25 at causal publication. Its continuous crypto returns were negative and registered screenfailed. Equity is one independent conditional-entry hypothesis,not qualified crypto transplant.",
    indicator={"factor_id": "core_equity_adx_14", "period": 14, "threshold": 25,
        "stage": "research", "TA_Lib_reference_wrapper": "0.8.2", "TA_Lib_reference_core": "0.8.1",
        "upstream_source_url": "https://github.com/TA-Lib/ta-lib/blob/v0.8.1/src/ta_func/ta_ADX.c",
        "missing_policy": "retain complete venue calendar;restart28-observation formation after unknown HLC",
        "corporate_basis": "same-day nominal high/close and low/close ratios times total-return close;no executable quote changed",
        "label_horizons": [5, 21], "diagnostic_sign": "raw unsigned ADX,not signoptimized",
        "conditional_account_runs": "predeclared regardless unconditional raw factor gate;no valid-alpha claim withoutnativefactor thresholds"},
    parents=parents, known_candidates=old["known_candidates"] + rows,
    prior_factor_evidence=old.get("factor_evidence", {}),
    limitations=old["limitations"] + ["Source ADX filter failed crypto laterhistory;no inherited validation",
        "Unsigned trendstrength is not upwardsdirection;equity entry gate has no verifiedbenefit before study",
        "US fixed2022cohort495 plus7nonalpha childcodes;publicproviderprice/actionhistory andvolume notexchangecertified",
        "All windows alreadyobserved;no newindependentOOS or live/paper authorization"],
    raw_nominal=str(HERE.parent / "broad_price_units_20261105_v1/nominal_price_candidates.parquet"),
    raw_US_tri=str(HERE.parent / "high52_momentum_native_20261106_v1/inputs/US/total_return.csv"),
    parent_completion_sha256=sha(V7 / "completion.json"), parent_protocol_sha256=sha(V7 / "protocol.json"))
p["raw_input_hashes"] = {f: sha(f) for f in [p["raw_nominal"], p["raw_US_tri"], *old["input_hashes"]]}
files = [ROOT / f for f in ["agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
    "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/cash_rebalance_retry.py",
    "agent/backtest/engines/equity_profit_guard.py", "agent/backtest/campaigns.py", "agent/backtest/metrics.py",
    "agent/src/factors/session_trend.py", "agent/src/factors/zoo/core/equity_adx_14.py",
    "agent/src/factors/horizon_research.py", "agent/src/factors/registry.py", "agent/src/tools/factor_analysis_tool.py",
    "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py",
    "agent/src/skills/strategy-dev-manager/SKILL.md", "agent/src/skills/factor-research/SKILL.md",
    "agent/tests/factors/test_session_trend.py", "agent/tests/test_timed_rebalance_selector.py",
    "agent/tests/test_crypto_equity_entry_quality.py", "agent/tests/data/adx14_talib_reference.json"]]
files += [HERE / f for f in ["common.py", "admission.py", "prepare.py", "freeze.py", "run_native.py",
    "us_signal.py", "hk_signal.py", "prior_source_receipt.json"]]
p["source_hashes"] = {str(f): sha(f) for f in files}
crypto = ROOT.parent / "freqtrade"
paths = [crypto / f for f in ["research/crypto/strategies/donchian_trend_quality.py",
    "research/crypto/donchian_trend_quality_plan_v001.json",
    "user_data/crypto_quant/donchian_trend_quality_run_v001/evaluation.json"]]
evaluation = read(paths[-1])
assert not evaluation["registered_screen_passed"] and not evaluation["production_eligible"]
for case in evaluation["cases"]:
    for f in case["result"]["source_files"]:
        assert sha(f["path"]) == f["sha256"], f["path"]
        paths.append(Path(f["path"]))
p["source_learning"] = {str(f): sha(f) for f in paths}
for f, digest in {**p["source_hashes"], **p["source_learning"]}.items():
    target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(Path(f).read_bytes())
for f, d in p["protected_hashes"].items():
    assert sha(f) == d, f
save(HERE / "protocol.json", p)
save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"),
    "new_factor_outcomes_seen": 0, "new_candidate_outcomes_seen": 0,
    "rawcrypto_failure_seen_and_preserved": True, "parameter_grid": False,
    "native_accounts": 32, "fresh_off_controls": 16, "factor_calls": 8})
print("FROZEN32nativeaccounts+8factoranalysis;0newoutcomesseen")
