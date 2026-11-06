"""Orchestrate official tools. Account execution is exclusively native backtest."""

from pathlib import Path
import argparse
import hashlib
import json
import os
import sys
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "agent"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


SIGNAL = (HERE / "signal_template.py").read_text()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--names", nargs="+")
    ap.add_argument("--costs", nargs="+", default=["standard", "stress"])
    ap.add_argument("--claims", nargs="+", default=["gross", "zero"])
    ap.add_argument("--allocation-completion", choices=["yes", "no"], default="yes")
    args = ap.parse_args()
    p = json.loads((HERE / "protocol.json").read_text())
    prepared = json.loads((HERE / "prepared.json").read_text())
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    env = {
        "VIBE_TRADING_HOME": str(out),
        "VIBE_TRADING_HYPOTHESES_PATH": str(out / "hypotheses.json"),
        "VIBE_TRADING_STRATEGY_STORE_DB_PATH": str(out / "strategy_store.db"),
        "VIBE_TRADING_ALLOWED_RUN_ROOTS": str(out),
        "VIBE_TRADING_ALLOWED_FILE_ROOTS": str(HERE),
        "VIBE_TRADING_DATA_CACHE": "false",
        "PYTHONDONTWRITEBYTECODE": "1",
        "MPLCONFIGDIR": str(out / "matplotlib"),
    }
    os.environ.update(env)
    sys.dont_write_bytecode = True
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    from src.config.paths import get_runtime_root

    assert get_runtime_root() == out and get_store().db_path == out / "strategy_store.db"
    receipts = []
    accounts = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        if result.get("status") != "ok":
            raise ValueError(result)
        return result

    from src.tools.factor_analysis_tool import FactorAnalysisTool
    from src.tools.sdm_status_tool import SdmStatusTool

    call(SdmStatusTool(), action="list")
    factors = {}
    entries = [
        ("HQM", "core_community_hqm", "mccullum_hqm"),
        ("CLENOW90", "core_clenow_momentum90", "clenow90"),
        ("DBETA80", "core_downside_beta12", "ang_downside"),
        ("M12_PRICE", "core_community_hqm", "mccullum_hqm"),
        ("SLOPE90", "core_clenow_momentum90", "clenow90"),
        ("BETA80", "core_downside_beta12", "ang_downside"),
    ]
    catalog = {r["id"]: r for r in json.loads((HERE / "source_catalog.json").read_text())}
    for name, fid, sid in entries:
        source = catalog[sid]
        duplicate = any(r["class"] == "duplicate" for r in prepared["correlations"].get(name, {}).values())
        artifact = call(
            SdmRegisterTool(),
            artifact_type="factor",
            name=name,
            universe="US frozen issuer cohort; source-faithful formula with disclosed account adaptation",
            source_paper=source["title"],
            source_url=source["url"],
            formula_latex=p["formulas"].get(name, "Matched component control for " + name),
            columns_required=["close"],
            developer="Local multi-source factor research",
            model_version="multisource_factor_rd_v1",
            artifact_version=prepared["native_factor_source_hashes"][fid],
            intended_use="Historical diagnostic only; duplicate candidates retained solely for component comparison",
            limitations="Seen historical data; not full source-strategy or independent OOS validation",
        )["artifact"]
        fdir = HERE / "inputs/factors"
        dest = out / "factor_run/artifacts/factor" / name
        result = call(
            FactorAnalysisTool(),
            factor_csv=str(fdir / f"{name}.csv"),
            return_csv=str(fdir / f"{name}_returns.csv"),
            output_dir=str(dest),
            n_groups=5,
        )
        factors[name] = {
            "artifact_id": artifact["id"],
            "registry_id": fid,
            "source_id": sid,
            "duplicate": duplicate,
            "result": result,
            "output_dir": str(dest),
        }
    save(HERE / "factor_results.json", factors)
    for name in args.names or p["names"]:
        for cost in args.costs:
            for claim in args.claims:
                key = f"{name}_{cost}_{claim}_{args.allocation_completion}"
                note = "Frozen previously viewed history; research only. Local extensions on native engine. No deployment or profit qualification. See source-bound protocol and explicit accounting assumptions."
                h = call(
                    CreateHypothesisTool(),
                    title=key,
                    thesis="Test a frozen paper/creator-derived equity factor or its matched control through the native workflow.",
                    status="testing",
                    universe="US frozen 2022 historical cohort",
                    signal_definition="Native cross-sectional ranking of paper scores on frozen monthly issuer mask; next-session opening execution.",
                    data_sources=["local"],
                    skills=["factor-research", "strategy-dev-manager"],
                    invalidation_notes=note,
                )["hypothesis"]
                hid = h["hypothesis_id"]
                generated = call(
                    GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=p["warmup_start"], end_date=p["end"]
                )
                run = Path(generated["run_dir"])
                call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                signal = run / "code" / "signal_engine.py"
                signal.write_text(
                    SIGNAL.replace('MODE = "HQM"', "MODE = " + repr("ETF" if name in ("SPY", "MTUM") else name))
                )
                import ast

                ast.parse(signal.read_text())
                artifact = call(
                    SdmRegisterTool(),
                    artifact_type="strategy",
                    name=f"native_{args.batch}_{key}",
                    universe="US frozen historical common cohort or named ETF control",
                    hypothesis_id=hid,
                    signal_definition=note,
                    entry_rules="Completed monthly target, native one-bar lag; positive target increases at open subject to settled cash.",
                    exit_rules="Monthly target reductions; source-bound actions; native final liquidation.",
                    position_sizing="10000 USD, whole-share unlevered, native opening NAV, frozen weights.",
                    signal_engine_path=str(signal),
                    developer="Local research extension on Vibe-Trading",
                    model_version="multisource_factor_rd_v1",
                    artifact_version=sha(signal),
                    intended_use="Historical research only",
                    limitations=note,
                )["artifact"]
                symbols = {name} if name in ("SPY", "MTUM") else set(prepared["stock_symbols"]) | {"SPY"}
                symbols |= {e["child"][:-3] for e in p["events"] if e.get("child") and e["symbol"][:-3] in symbols}
                codes = sorted(s + ".US" for s in symbols)
                manifest = {m["symbol"]: m for m in prepared["price_manifest"]}
                bridge = run / "data_bridge.yaml"
                columns = (
                    {}
                    if name in ("SPY", "MTUM")
                    else {
                        "paper_score": "score_" + name,
                        "risk_volatility": "vol12",
                        "eligible": "eligible",
                        "issuer_key": "issuer_key",
                    }
                )
                bridge.write_text(
                    yaml.safe_dump(
                        {
                            "sources": [
                                {"symbol": s, "type": "csv", "path": manifest[s]["path"], "columns": columns}
                                for s in codes
                            ]
                        }
                    )
                )
                os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                config = json.loads((run / "config.json").read_text())
                c = p["costs"][cost]
                config.update(
                    codes=codes,
                    source="local",
                    initial_cash=p["initial_cash"],
                    evaluation_start_date=p["start"],
                    position_adjustment="rebalance",
                    rebalance_mask=p["rebalance_dates"],
                    us_whole_shares=True,
                    us_complete_buy_allocation=args.allocation_completion == "yes",
                    us_commission=float(c["fee_bps"]) / 10000,
                    us_minimum_fee=float(c["minimum_fee"]),
                    slippage_us=float(c["slippage_bps"]) / 10000,
                    us_cash_account=True,
                    us_settlement_dates=p["settlement_dates"],
                    us_corporate_actions=[e for e in p["events"] if e["symbol"] in codes],
                    us_unknown_cash_claim_value=claim,
                    artifact_id=artifact["id"],
                    bench_type="initial",
                )
                save(run / "config.json", config)
                files = [
                    "agent/backtest/engines/base.py",
                    "agent/backtest/engines/global_equity.py",
                    "agent/backtest/engines/us_cash_account.py",
                    "agent/backtest/loaders/local_loader.py",
                    "agent/src/tools/backtest_tool.py",
                    "agent/src/core/runner.py",
                    "agent/backtest/runner.py",
                ]
                save(
                    run / "research_provenance.json",
                    {
                        "protocol_sha256": sha(HERE / "protocol.json"),
                        "prepared_sha256": sha(HERE / "prepared.json"),
                        "config_sha256": sha(run / "config.json"),
                        "signal_sha256": sha(signal),
                        "bridge_sha256": sha(bridge),
                        "source_sha256": {f: sha(ROOT / f) for f in files},
                        "inputs": {s: manifest[s]["sha256"] for s in codes},
                        "independent_oos": False,
                        "promotion_eligible": False,
                    },
                )
                print("START " + key, flush=True)
                result = json.loads(run_backtest(str(run)))
                save(run / "backtest_tool_receipt.json", result)
                if result.get("status") == "ok":
                    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=note)
                row = {
                    "key": key,
                    "name": name,
                    "cost": cost,
                    "claim": claim,
                    "run_dir": str(run),
                    "status": result.get("status"),
                    "bench": result.get("bench_record"),
                    "artifact_id": artifact["id"],
                    "hypothesis_id": hid,
                }
                history = get_store().get_bench_history(artifact["id"])
                from dataclasses import asdict

                save(run / "bench_readback.json", [asdict(b) for b in history])
                row["bench_rows"] = len(history)
                accounts.append(row)
                save(out / "accounts.json", accounts)
                print("DONE " + json.dumps(row), flush=True)
    save(
        out / "batch_receipt.json",
        {
            "accounts": accounts,
            "official_tools": [r["tool"] for r in receipts],
            "native_backtest_calls": len(accounts),
            "runtime": env,
            "real_orders_submitted": 0,
        },
    )


if __name__ == "__main__":
    main()
