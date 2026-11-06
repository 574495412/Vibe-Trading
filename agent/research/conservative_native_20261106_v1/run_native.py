"""Execute the complete native research lifecycle in an isolated store."""
import argparse
from dataclasses import asdict
import json
import os
import sys

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="main_v1")
    parser.add_argument("--contract", default="execution_contract.json")
    parser.add_argument("--names", nargs="+")
    args = parser.parse_args()
    p, prep = read(HERE / "protocol.json"), read(HERE / "prepared.json")
    contract_path = HERE / args.contract
    execution = read(contract_path)
    if args.contract == "execution_contract.json":
        assert prep["execution_contract_sha256"] == sha(contract_path)
    else:
        assert execution["prepared_sha256"] == sha(HERE / "prepared.json")
        assert args.names == execution["repair_names"]
    p["events"] = execution["events"]
    assert prep["protocol_sha256"] == sha(HERE / "protocol.json")
    assert all(not r["duplicate"] for r in prep["correlations"].values())
    for path, digest in prep["factor_hashes"].items():
        assert sha(path) == digest
    manifest = {r["symbol"]: r for r in prep["price_manifest"]}
    for r in manifest.values():
        assert sha(r["path"]) == r["sha256"]
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), VIBE_TRADING_DATA_CACHE="false", PYTHONDONTWRITEBYTECODE="1", MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    receipts = []

    def call(tool, **kwargs):
        r = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": r})
        save(out / "tool_receipts.json", receipts)
        if r.get("status") != "ok":
            raise ValueError(r)
        return r

    call(SdmStatusTool(), action="list")
    factor_arts = {}
    diagnostics = {}
    for name, factor_id in p["factor_ids"].items():
        factor_arts[name] = call(SdmRegisterTool(), artifact_type="factor", name=factor_id, universe="US fixed2022 issuercohort", source_url=p["source_url"],
            formula_latex=p["formulas"][name], columns_required=["monthly source inputs"], developer="Local source-defined native extension", model_version=HERE.name,
            artifact_version=sha(HERE / "protocol.json"), intended_use="Historical diagnostic", limitations=p["scope"])["artifact"]["id"]
    for name in ["LOWVOL", "MOM", "NPY", "COMPOSITE"]:
        diagnostics[name] = call(FactorAnalysisTool(), factor_csv=str(HERE / "inputs/factors" / (name + ".csv")), return_csv=str(HERE / "inputs/factors/returns.csv"), output_dir=str(out / "factor" / name), n_groups=5)
    factor_output = "factor_results.json" if args.batch == "main_v1" else f"factor_results_{args.batch}.json"
    save(HERE / factor_output, {"artifact_ids": factor_arts, "results": diagnostics, "factor_diagnostic_not_account_performance": True})
    accounts = []
    template = (HERE / "signal_template.py").read_text()
    for name in args.names or p["names"]:
        fixed = {name: 1.} if name in {"SPY", "MTUM", "QQQ"} else {"QUAL": .5, "MTUM": .5} if name == "INCUMBENT" else None
        symbols = set(fixed) if fixed else set(prep["stock_symbols"]) | {"SPY"}
        symbols |= {e["child"][:-3] for e in p["events"] if e.get("child") and e["symbol"][:-3] in symbols}
        codes = sorted(s + ".US" for s in symbols)
        for cost, c in p["costs"].items():
            for claim in p["claim_cases"]:
                key = f"{name}_{cost}_{claim}"
                note = p["scope"] + "; " + p["account"]
                h = call(CreateHypothesisTool(), title=key, thesis="Test frozen Conservative Formula adaptations, components and strong controls", status="testing", universe="US cash equity", signal_definition=p["selection"], data_sources=["local"], skills=["factor-research", "strategy-dev-manager"], invalidation_notes=note)["hypothesis"]
                hid = h["hypothesis_id"]
                generated = call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=p["warmup_start"], end_date=p["end"])
                from pathlib import Path
                run = Path(generated["run_dir"])
                call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                signal = run / "code/signal_engine.py"
                signal.write_text(template.replace('MODE = "CF100"', "MODE = " + repr("FIXED" if fixed else name)))
                artifact = call(SdmRegisterTool(), artifact_type="strategy", name="native_cf_" + key, universe="US fixedcohort or ETF control", hypothesis_id=hid,
                    source_url=p["source_url"], signal_definition=p["selection"] if not fixed else str(fixed), entry_rules="Quarterlystock/monthlyETF target, native nextsessionopen", exit_rules="Dated replacements, native terminal liquidation", position_sizing=p["account"], signal_engine_path=str(signal), developer="Local Vibe native research", model_version=HERE.name, artifact_version=sha(signal), intended_use="Historical account comparison", limitations=note)["artifact"]
                inputdir = run / "input"
                inputdir.mkdir()
                bridge_rows = []
                for s in codes:
                    path = manifest[s]["path"]
                    columns = {k: k for k in ["score_LOWVOL", "score_MOM", "score_NPY", "eligible", "issuer_key"]}
                    if fixed:
                        frame = pd.read_csv(path)
                        frame["control_weight"] = fixed.get(s[:-3], 0.)
                        path = inputdir / (s + ".csv")
                        frame.to_csv(path, index=False)
                        columns = {"control_weight": "control_weight"}
                    bridge_rows.append({"symbol": s, "type": "csv", "path": str(path), "columns": columns})
                bridge = run / "data_bridge.yaml"
                bridge.write_text(yaml.safe_dump({"sources": bridge_rows}))
                os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                config = read(run / "config.json")
                config.update(codes=codes, source="local", initial_cash=p["initial_cash"], evaluation_start_date=p["start"], position_adjustment="rebalance", rebalance_mask=p["rebalance_dates"] if fixed else p["quarterly_rebalance_dates"],
                    us_whole_shares=True, us_complete_buy_allocation=True, us_commission=float(c["fee_bps"]) / 10000, us_minimum_fee=float(c["minimum_fee"]), slippage_us=float(c["slippage_bps"]) / 10000,
                    us_cash_account=True, us_settlement_dates=p["settlement_dates"], us_corporate_actions=[e for e in p["events"] if e["symbol"] in codes], us_unknown_cash_claim_value=claim,
                    artifact_id=artifact["id"], bench_type="initial")
                save(run / "config.json", config)
                files = ["agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py", "agent/backtest/engines/us_cash_account.py", "agent/backtest/loaders/local_loader.py", "agent/src/tools/backtest_tool.py", "agent/src/core/runner.py", "agent/backtest/runner.py", "agent/backtest/engines/corporate_action_inputs.py", "agent/src/factors/zoo/core/equity_lowvol36m.py", "agent/src/factors/zoo/core/equity_mom12m.py", "agent/src/factors/zoo/core/equity_npy24m.py"]
                save(run / "research_provenance.json", {"protocol_sha256": sha(HERE / "protocol.json"), "prepared_sha256": sha(HERE / "prepared.json"), "config_sha256": sha(run / "config.json"), "signal_sha256": sha(signal), "bridge_sha256": sha(bridge), "source_sha256": {f: sha(ROOT / f) for f in files}, "inputs": {s: manifest[s]["sha256"] for s in codes}, "execution_contract_path": str(contract_path), "execution_contract_sha256": sha(contract_path), "bridge_input_hashes": {r["path"]: sha(r["path"]) for r in bridge_rows}})
                print("START", key, flush=True)
                r = json.loads(run_backtest(str(run)))
                save(run / "backtest_tool_receipt.json", r)
                if r.get("status") == "ok":
                    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=note)
                history = get_store().get_bench_history(artifact["id"])
                save(run / "bench_readback.json", [asdict(x) for x in history])
                row = {"key": key, "name": name, "cost": cost, "claim": claim, "run_dir": str(run), "status": r.get("status"), "bench": r.get("bench_record"), "artifact_id": artifact["id"], "hypothesis_id": hid, "bench_rows": len(history)}
                accounts.append(row)
                save(out / "accounts.json", accounts)
                print("DONE", key, row["status"], row["bench"], flush=True)
    save(out / "batch_receipt.json", {"accounts": accounts, "native_backtest_calls": len(accounts), "real_orders_submitted": 0})


if __name__ == "__main__":
    main()
