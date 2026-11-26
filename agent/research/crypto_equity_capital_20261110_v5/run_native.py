"""Frozen original strategies and capital-lifecycle changes, native accounts only."""

import argparse
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import time
from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    p = read(HERE / "protocol.json")
    prep = read(HERE / "runtime/inputs_v1/prepared.json")
    for f, d in {**p["source_hashes"], **p["protected_hashes"], **p["input_hashes"], **prep["input_hashes"]}.items():
        assert sha(f) == d, f
    assert prep["protocol_sha256"] == sha(HERE / "protocol.json")
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_DATA_CACHE="false",
        MPLCONFIGDIR=str(out / "matplotlib"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    import yaml

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    save(out / "protocol.json", p)
    save(out / "isolation.json", {"isolated": True, "db": str(get_store().db_path), "services_changed": 0})
    receipts = []
    rows = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result

    call(SdmStatusTool(), action="list")
    for market, policies in p["policies"].items():
        for window, period in p["windows"][market].items():
            for policy in policies:
                if market == "US":
                    data_bridge = yaml.safe_load(Path(prep["US_bridge"]).read_text())
                    if policy in ["benchmark", "aggressive"]:
                        symbol = "SPY.US" if policy == "benchmark" else "QQQ.US"
                        path = HERE / "runtime/inputs_v1/benchmarks" / (symbol + ".csv")
                        data_bridge = {
                            "sources": [
                                {
                                    "symbol": symbol,
                                    "type": "csv",
                                    "path": str(path),
                                    "columns": {"allocation_weight": "allocation_weight"},
                                }
                            ]
                        }
                        code = "class SignalEngine:\n    def generate(self, data_map):\n        return {s:f.allocation_weight for s,f in data_map.items()}\n"
                        sizing = symbol + "100% target; native whole shares,fees,cash,capacity;no leverage"
                    else:
                        code = Path(p["strong_signal"]).read_text()
                        sizing = "Actual-held top10,at most1elective replacement,10%each;1x"
                else:
                    data_bridge = {
                        "sources": [
                            {
                                "symbol": s,
                                "type": "csv",
                                "path": file,
                                "columns": {n: n for n in ["riskadj_score", "core_member", "active"]},
                            }
                            for s, file in prep["HK"][window]["inputs"].items()
                        ]
                    }
                    code = (HERE / "hk_signal.py").read_text()
                    sizing = "Actual-held top3,at most1elective replacement,80%/3each;1x"
                ast.parse(code)
                for cost in p["costs"]:
                    for claim in p["claim_cases"]:
                        mode = "settlement" if "retry" in policy else "off"
                        key = f"{market}_{window}_{policy}_{cost}_{claim}"
                        row = {
                            "key": key,
                            "market": market,
                            "window": window,
                            "policy": policy,
                            "cost": cost,
                            "claim": claim,
                            "retry_mode": mode,
                        }
                        print("START", key, flush=True)
                        began = time.monotonic()
                        try:
                            parent = (
                                next(x for x in p["strong_accounts"] if x["cost"] == cost and x["claim"] == claim)
                                if market == "US"
                                else next(
                                    x
                                    for x in p["hk_parents"]
                                    if x["window"] == window
                                    and x["cost"] == cost
                                    and x["claim"] == claim
                                    and x["policy"] == "core"
                                    and x["retry_mode"] == "off"
                                )
                            )
                            cfg = read(Path(parent["run_dir"]) / "config.json")
                            hypothesis = call(
                                CreateHypothesisTool(),
                                title=key,
                                status="testing",
                                universe="equity_" + market.lower(),
                                thesis=p["hypotheses"][market],
                                signal_definition=p["rules"][market],
                                data_sources=["local"],
                                skills=["strategy-dev-manager"],
                                invalidation_notes="Previouslyobserved history;no independentOOS/deployment;volumeunits remain sourceproxy",
                            )
                            hid = hypothesis["hypothesis"]["hypothesis_id"]
                            row["hypothesis_id"] = hid
                            generated = call(
                                GenerateBacktestConfigTool(),
                                hypothesis_id=hid,
                                start_date=cfg["start_date"],
                                end_date=period["end"],
                            )
                            run = Path(generated["run_dir"])
                            row["run_dir"] = str(run)
                            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                            signal = run / "code/signal_engine.py"
                            signal.write_text(code)
                            artifact = call(
                                SdmRegisterTool(),
                                artifact_type="strategy",
                                name=key,
                                hypothesis_id=hid,
                                universe="equity_" + market.lower(),
                                signal_definition=p["rules"][market],
                                entry_rules="Completed monthly close, native next open",
                                exit_rules="Monthly selection,forced eligibility/corporate actions,native terminal liquidation",
                                position_sizing=sizing,
                                signal_engine_path=str(signal),
                                developer="Local native capital-lifecycle adaptation",
                                model_version=HERE.name,
                                artifact_version=sha(signal),
                                intended_use="isolated historical research",
                                limitations="; ".join(p["limitations"]),
                            )
                            aid = artifact["artifact"]["id"]
                            row["artifact_id"] = aid
                            cfg.update(
                                evaluation_start_date=period["start"],
                                end_date=period["end"],
                                artifact_id=aid,
                                bench_type="initial",
                                equity_max_previous_volume_fraction=0.001,
                                cash_rebalance_retry_sessions=5 if mode == "settlement" else 0,
                            )
                            cfg["rebalance_mask"] = [
                                d for d in cfg["rebalance_mask"] if period["start"] <= d <= period["end"]
                            ]
                            if market == "US" and policy in ["benchmark", "aggressive"]:
                                cfg["codes"] = [symbol]
                                cfg["us_corporate_actions"] = p["benchmark_events"][symbol]
                            save(run / "config.json", cfg)
                            bridge = run / "data_bridge.yaml"
                            bridge.write_text(yaml.safe_dump(data_bridge))
                            os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                            hashes = {s["path"]: sha(s["path"]) for s in data_bridge["sources"]}
                            save(
                                run / "research_provenance.json",
                                {
                                    "protocol_sha256": sha(HERE / "protocol.json"),
                                    "input_hashes": hashes,
                                    "config_sha256": sha(run / "config.json"),
                                    "signal_sha256": sha(signal),
                                    "bridge_sha256": sha(bridge),
                                    "case": row.copy(),
                                },
                            )
                            result = json.loads(run_backtest(str(run)))
                            save(run / "backtest_tool_receipt.json", result)
                            row.update(
                                status=result["status"], bench=result.get("bench_record"), error=result.get("error")
                            )
                            if result["status"] == "ok":
                                call(
                                    LinkAutopilotBacktestTool(),
                                    hypothesis_id=hid,
                                    run_dir=str(run),
                                    notes=p["rules"][market],
                                )
                            history = [asdict(b) for b in get_store().get_bench_history(aid)]
                            save(run / "bench_readback.json", history)
                            row["bench_rows"] = len(history)
                            call(SdmStatusTool(), action="detail", artifact_id=aid)
                            if market == "US" and window == "full" and policy == "core" and result["status"] == "ok":
                                parity = {
                                    name: sha(run / "artifacts" / name)
                                    == sha(Path(parent["run_dir"]) / "artifacts" / name)
                                    for name in p["parent_parity_files"]
                                }
                                save(run / "parent_parity.json", parity)
                                row["parent_byte_parity"] = all(parity.values())
                        except Exception as exc:
                            row.update(status="error", error=str(exc))
                        row["elapsed_seconds"] = round(time.monotonic() - began, 3)
                        rows.append(row)
                        save(out / "accounts.json", rows)
                        print("DONE", key, row["status"], row.get("error"), flush=True)
    for f, d in {**p["source_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    save(
        out / "completion.json",
        {
            "attempts": len(rows),
            "successes": sum(r["status"] == "ok" for r in rows),
            "benches": sum(r.get("bench_rows", 0) for r in rows),
            "orders": 0,
            "services_changed": 0,
        },
    )


if __name__ == "__main__":
    main()
