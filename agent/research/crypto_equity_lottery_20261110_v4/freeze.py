"""Predeclare two crypto-source equity hypotheses before new empirical outcomes."""

from datetime import datetime, timezone
from pathlib import Path
import subprocess
from common import HERE, ROOT, V2, V3, ETF, HK, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists(), "Preserve frozen evidence"
    parent = read(V3 / "protocol.json")
    p = {k: parent[k] for k in ["windows", "costs", "claim_cases", "protected_hashes"]}
    p.update(
        schema="crypto-equity-lottery.v4",
        frozen_at_utc=datetime.now(timezone.utc).isoformat(),
        goal="提高同账户净收益、绝对收益与盈利月份比例；保留失败和独立验证缺口",
        owner={
            "version": "0.1.18",
            "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "native": "Registry/factor_analysis -> hypothesis/config/scaffold/SignalEngine/backtest/link/SQLite bench",
            "local": "equity-session adaptations of crypto research factors; fixed equal-rank combination and native cash-account extensions",
        },
        markets={m: dict(r) for m, r in parent["markets"].items()},
        policies={
            "US": ["core", "benchmark", "aggressive", "equal", "momentum", "maxblend", "salienceblend"],
            "HK": ["core", "benchmark", "equal", "maxblend", "salienceblend"],
        },
        research_candidates=["maxblend", "salienceblend"],
        retry_modes={"settlement": 5},
        expected_accounts=96,
        factor_ids={
            "riskadj_score": "core_risk_adjusted_momentum_252_21",
            "max7_score": "core_equity_neg_max_return_7",
            "salience_score": "core_equity_neg_salience_30",
        },
        diagnostic_horizons=[7, 21],
        diagnostic_factors=["riskadj_score", "max7_score", "salience_score", "maxblend", "salienceblend"],
        factor_acceptance={
            "primary_horizon": 7,
            "both_windows_required": True,
            "ic_mean_gt": 0.03,
            "ir_gt": 0.5,
            "ic_positive_ratio_gt": 0.55,
            "ic_count_gte": 24,
            "rule": "Candidate blend AND its new raw factor must pass all thresholds in both windows; horizon21 diagnostic only. No sign or horizon switching.",
        },
        dedup={
            "comparators": ["core_equity_max_month", "core_low_volatility_63"],
            "dates": "all active completed month-ends/full window",
            "metric": "absolute mean daily cross-sectional Spearman on common cells, minimum5",
            "duplicate_gte": 0.99,
            "variant_gte": 0.90,
            "action": "duplicate/variant cannot be claimed independent discovery; duplicate fails alpha promotion, fixed comparison accounts may run as diagnostic",
        },
        rules={
            "maxblend": "Equal average cross-sectional percentile ranks of riskadj252_21 and negative maximum7 log return; high score long. No rank/sign tuning.",
            "salienceblend": "Equal average ranks of riskadj252_21 and negative salience30, using market TRI benchmark, delta0.7/theta0.1/average descending salience ranks. No parameter tuning.",
            "momentum": "Same-pool riskadj252_21 top2 equal100% US; HK aliases existing core top3 equal80%.",
            "allocation": "Complete month-end close panels, lexicographic ties, next-session open. US top2 equal100%; HK top3 equal80%. Common finite feature eligibility. No shorts/leverage.",
        },
        acceptance={
            "economic": "Every full/replay x standard/stress x gross/zero case: positive profit,CAGR strictly above existingcore,market,same-pool momentum AND strongest simple control(core/benchmark/equal/aggressive ifUS),DD<=35%,winningmonths strictly above core,>=24months.",
            "factor": "Raw and blend primary7session native diagnostic gates plus dedup must pass before historical factor promotion; account-only improvement insufficient.",
            "win": "Aftercost NAV positive months/all months includingzero. Native net closed-slice win/PF secondary; no winner-only campaign denominator.",
            "independence": "all history previously observed,full/replay overlap; historical pass is not independent validation or deployment approval",
        },
        limitations=[
            "fixed surviving US5ETF/HK10 stocks,not wholemarkets;no delisted universe",
            "US5ETF has strongly correlated exposures and minimal IC cross-section;not5independent risks",
            "source vintage not historical revision database;issuer payable not broker receipt",
            "HK prior2019 TRI NaNs remain NaN;unsupported held corporate actions still abort",
            "all prior project searches and280 native accounts in this goal are known trials",
            "gross issuer TRI for ranking;US cash dividends modeled30% withholding;fees/capacity/settlement conservative proxies",
            "crypto factor validated metadata does not transfer;no exact original-paper replication",
        ],
        authorization="isolated research only;no orders/deployment/servicechanges",
        independent_oos=False,
    )
    us = p["markets"]["US"]
    us.update(
        codes=["MTUM.US", "QQQ.US", "QUAL.US", "SPY.US", "USMV.US", "VLUE.US"],
        members=["MTUM.US", "QQQ.US", "QUAL.US", "USMV.US", "VLUE.US"],
        equal="samefiveETF20%each",
        aggressive="QQQ100%monthly",
    )
    sources = [
        ROOT / "agent/src/factors/zoo/core" / name
        for name in ["crypto_neg_max_return_7.py", "crypto_neg_salience_30.py"]
    ]
    p["source_learning"] = {str(f): sha(f) for f in sources}
    p["source_boundary"] = (
        "Owning local crypto Registry implementation fully read. DOI/PDF requests denied; full papers not read. Crypto UTC calendar replaced by explicit venue sessions as declared local extension; recent crypto negative returns and NFI tail losses are not success evidence."
    )
    raw = [ETF / n for n in ["data.json", "data_admission_v2.json", "issuer_data.json", "extract_issuer.py"]]
    raw += [
        V2 / "runtime/inputs_v2/prepared.json",
        HK / "prepared.json",
        HK / "inputs_v3/total_return.csv",
        HK / "inputs_v3/events.json",
    ]
    raw += [HK / "inputs_v3" / (s + ".csv") for s in p["markets"]["HK"]["codes"]]
    issuer = read(ETF / "issuer_data.json")
    for file, digest in issuer["sources"].items():
        assert sha(file) == digest, file
        raw.append(Path(file))
    p["raw_input_hashes"] = {str(f): sha(f) for f in raw}
    files = [
        ROOT / f
        for f in [
            "agent/src/factors/session_lottery.py",
            "agent/src/factors/registry.py",
            "agent/src/factors/horizon_research.py",
            "agent/src/factors/factor_analysis_core.py",
            "agent/src/tools/factor_analysis_tool.py",
            "agent/src/tools/backtest_tool.py",
            "agent/src/tools/autopilot_tool.py",
            "agent/src/core/runner.py",
            "agent/backtest/runner.py",
            "agent/backtest/loaders/local_loader.py",
            "agent/backtest/engines/base.py",
            "agent/backtest/engines/global_equity.py",
            "agent/backtest/engines/us_cash_account.py",
            "agent/backtest/engines/cash_rebalance_retry.py",
            "agent/backtest/metrics.py",
            "agent/src/skills/factor-research/SKILL.md",
            "agent/src/skills/strategy-dev-manager/SKILL.md",
        ]
    ]
    files += [
        ROOT / "agent/src/factors/zoo/core" / n
        for n in [
            "risk_adjusted_momentum_252_21.py",
            "equity_neg_max_return_7.py",
            "equity_neg_salience_30.py",
            "equity_max_month.py",
            "low_volatility_63.py",
        ]
    ]
    files += [HERE / n for n in ["common.py", "freeze.py", "prepare.py", "signal_engine.py", "run_native.py"]]
    p["source_hashes"] = {str(f): sha(f) for f in files}
    p["source_snapshots"] = {}
    for f, digest in p["source_hashes"].items():
        target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(f).name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(f).read_bytes())
        p["source_snapshots"][f] = str(target)
    for f, digest in p["protected_hashes"].items():
        assert sha(f) == digest, f
    save(HERE / "protocol.json", p)
    save(
        HERE / "freeze_receipt.json",
        {
            "protocol_sha256": sha(HERE / "protocol.json"),
            "new_factor_outcomes_seen": 0,
            "new_accounts_seen": 0,
            "factor_calls": 40,
            "accounts": 96,
            "parameter_optimization": False,
            "old_accounts_in_goal": 280,
        },
    )
    print("FROZEN96accounts40factorcalls", sha(HERE / "protocol.json"))


if __name__ == "__main__":
    main()
