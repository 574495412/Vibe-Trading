"""Freeze allocation hypotheses and source ownership before new economic results."""

from datetime import datetime, timezone
from pathlib import Path
import subprocess

from common import HERE, ROOT, V1, SOURCE, HK_SOURCE, read, save, sha


def main():
    if (HERE / "protocol.json").exists():
        raise FileExistsError("Preserve the frozen allocation protocol")
    v1 = read(V1 / "protocol.json")
    crypto = ROOT.parent / "freqtrade"
    strength = crypto / "research/crypto/nfi_strength_allocation_20261107/StrengthAllocation.py"
    protocol = {
        "schema": "crypto-equity-allocation.v2", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "goal": "提高港美股同账户净收益、绝对收益和胜率，区分配置与敞口变化",
        "owner": {"project_version": "0.1.18", "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                  "documentation": ["agent/src/skills/strategy-dev-manager/SKILL.md", "agent/src/skills/factor-research/SKILL.md"],
                  "native": "Registry.compute -> factor_analysis -> SDM/hypothesis/config/scaffold/SignalEngine/backtest/link -> actual SQLite bench",
                  "local": "crypto source allocation extension,30session adaptation,monthly target logic,existingcash-account/lot/capacity interfaces and net-slice metrics"},
        "windows": {"full": {"start": "2021-01-04", "end": "2026-09-30"},
                    "replay": {"start": "2024-01-02", "end": "2026-09-30"}},
        "markets": {
            "US": {"warmup_start": "2018-01-02", "initial_cash": 10000, "currency": "USD", "budget": 1,
                   "codes": ["MTUM.US", "QUAL.US", "SPY.US"], "members": ["MTUM.US", "QUAL.US"],
                   "benchmark_symbol": "SPY.US", "core": "QUAL/MTUM50:50 monthly", "benchmark": "SPY100% monthly", "equal": "MTUM100% monthly"},
            "HK": {"warmup_start": "2018-01-02", "initial_cash": 100000, "currency": "HKD", "budget": 0.8,
                   "codes": sorted(v1["markets"]["HK"]["codes"]), "members": sorted(v1["markets"]["HK"]["members"]),
                   "benchmark_symbol": "2800.HK", "core": "unchanged10-name monthly risk-adjusted12-1momentum,top3equal,80%target", "benchmark": "2800 100%monthly", "equal": "same10names8%eachmonthly"},
        },
        "policies": ["core", "benchmark", "equal", "strength", "slots"],
        "rules": {
            "strength": "Keep original selected set and gross target budget. Before monthly execution multiply each core sleeve by1.75 if its30session totalreturn / benchmark30session totalreturn >=1.05,by0.65 if ratio<1,else1; normalize back to original total budget. No exposure increase or leverage assumed. Native lots/cash change realized exposure.",
            "slots": "Keep same risk-adjusted12-1 ranking,reduceUS2slots to1 andHK3slots to2;equalweights overchosen names,same grossbudget. This tests concentration,not stronger signals. No funding-availability screening or posthocstock deletion.",
            "allocation": "Once permonth at next exchange open;ineligible/unsupported events retain native guards. Monthly score weights persist between decisions;native execution obeys whole shares/boardlots,settled cash,fees,previoussessioncapacity and terminal liquidation.",
        },
        "factor_ids": ["core_risk_adjusted_momentum_252_21", "core_benchmark_relative_strength_30"],
        "factor_diagnostics": "Registry onTRI;21session nonoverlapping labels requiring completeinteriorprices and censoringunsupportedactions;bothwindows,all/train/replay subperiods.No factor selection or sign/parameter tuning. US has2members and cannot pass5nameIC/groups;keep failed/insufficient receipts,not inventedvalidity. Commonbenchmark leavesRS crosssectionrankidentical to30sessionmomentum,not independentalpha.",
        "costs": v1["costs"], "claim_cases": ["gross", "zero"], "expected_accounts": 80,
        "acceptance": {"every_matched_case": "netcalendarCAGR above core and benchmark,positiveabsoluteprofit,drawdown<=35%,profitablemonthshare above core,atleast24completecalendarmonths;report strongest simple control separately",
                       "market_promotion": "both windows and all4cost/claim cases must pass;anyaccountfailure leavesUNKNOWN,never treatpartialNAVassuccess",
                       "win_definition": "positive aftercost NAVreturn months / all commoncalendar months,includingzero-returnmonths.Nonoverlapping monthlyNAV bins are primarycomparability;net completed-slice win/PF are secondary and not independentroundtrips.",
                       "validation": "Previouslyobservedhistory only;even historicalgatepass cannot qualify independentvalidation or deployment"},
        "sources": {"NFI_X8": {"url": "https://www.freqtrade.io/en/stable/strategy-callbacks/#stake-size-management",
                    "local_source": str(strength), "sha256": sha(strength),
                    "commit": subprocess.check_output(["git", "-C", str(crypto), "rev-parse", "HEAD"], text=True).strip(),
                    "read_scope": "StrengthAllocation and FlatTopBoost complete file;allocation research reports,not full NFI signal audit",
                    "boundary": "Source is local Freqtrade extension ofX8v18.0.146,not upstreamNFI. Relativeallocation failed crypto comparison;fixedboost income gains also increasedexposure/drawdown. Those gains are not transferred returns or predictive evidence."}},
        "source_research_hashes": {str(p): sha(p) for p in [strength, crypto / "research/crypto/nfi_strength_allocation_20261107/README.md", crypto / "research/crypto/nfi80_flatboost_20261109/README.md"]},
        "limitations": ["allhistory previously observed/noindependentOOS", "USselectedETFpair,notwholeUSuniverse", "fixedHK10pool,current/partialhistoricalboardlots", "unsupportedTencent2022/2023 in-specie events may abort held accounts;not masked", "fees/capacityareproxies", "concentration changesexposure;noalphaefficiencyclaim", "full/replaywindows overlap and arenot independenttests", "earlier40nativecases plus project-wide searches remain known trials"],
        "authorization": "isolatedresearch only;noorders,deployment or servicechanges",
        "protected_hashes": v1["protected_hashes"],
    }
    native = [ROOT / p for p in ["agent/backtest/metrics.py", "agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py", "agent/backtest/loaders/local_loader.py", "agent/backtest/runner.py", "agent/src/core/runner.py",
        "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py", "agent/src/factors/registry.py", "agent/src/factors/factor_analysis_core.py",
        "agent/src/tools/factor_analysis_tool.py", "agent/src/factors/horizon_research.py", "agent/src/factors/zoo/core/risk_adjusted_momentum_252_21.py",
        "agent/src/factors/zoo/core/benchmark_relative_strength_30.py", "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
    native += [HERE / p for p in ["freeze.py", "prepare.py", "signal_engine.py", "run_native.py"]]
    protocol["source_hashes"] = {str(p): sha(p) for p in native}
    source = read(SOURCE / "prepared.json")
    hk = read(HK_SOURCE / "prepared.json")
    raw = [SOURCE / "prepared.json", HK_SOURCE / "prepared.json", HK_SOURCE / "inputs_v3/total_return.csv", HK_SOURCE / "inputs_v3/events.json"]
    raw += [Path(p["path"]) for p in source["prices"] if p["symbol"] in protocol["markets"]["US"]["codes"]]
    raw += [HK_SOURCE / "inputs_v3" / (s + ".csv") for s in protocol["markets"]["HK"]["codes"]]
    protocol["raw_input_hashes"] = {str(p): sha(p) for p in raw}
    for row in source["prices"]:
        if row["symbol"] in protocol["markets"]["US"]["codes"]:
            assert sha(row["path"]) == row["sha256"]
    for p in raw:
        if str(p) in hk["input_hashes"]:
            assert sha(p) == hk["input_hashes"][str(p)]
    for p, digest in protocol["protected_hashes"].items():
        assert sha(p) == digest
    save(HERE / "protocol.json", protocol)
    save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"), "new_economic_results_seen": 0,
         "candidate_market_pairs": 4, "parameter_optimization": False, "expected_accounts": 80})
    print("FROZEN", sha(HERE / "protocol.json"), "80nativecases")


if __name__ == "__main__":
    main()
