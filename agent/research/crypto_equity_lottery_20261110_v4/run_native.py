"""Only the owning native backtest produces account returns and trades."""

import argparse
import ast
from dataclasses import asdict
import importlib.util
from itertools import product
import os
from pathlib import Path
import re
import sys
import time

from common import HERE, ROOT, read, save, sha


def load_signal(path):
    spec = importlib.util.spec_from_file_location("transfer_signal", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--markets", nargs="+", default=["US", "HK"])
    args = parser.parse_args()
    protocol = read(HERE / "protocol_v4.json")
    prep = read(HERE / "runtime/inputs_v4/prepared.json")
    assert sha(HERE / "protocol_v4.json") == prep["protocol_sha256"]
    for path, digest in {**prep["input_hashes"], **protocol["source_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest, path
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
    import pandas as pd
    import yaml

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    save(
        out / "isolation.json",
        {"store": str(get_store().db_path), "hypotheses": str(out / "hypotheses.json"), "passed": True},
    )
    save(out / "protocol.json", protocol)
    receipts, rows = [], []

    def call(tool, **kwargs):
        result = read_json(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        if result.get("status") != "ok":
            raise RuntimeError(result)
        return result

    call(SdmStatusTool(), action="list")
    for market, window, retry_mode in product(args.markets, protocol["windows"], protocol["retry_modes"]):
        rules = {**protocol["markets"][market], **protocol["windows"][window]}
        prepared = prep["markets"][market][window]
        for policy in protocol["policies"][market]:
            data_map = {s: pd.read_csv(p, index_col=0, parse_dates=True) for s, p in prepared["inputs"].items()}
            for s, frame in data_map.items():
                if policy == "benchmark":
                    frame["allocation_weight"] = float(s == ("SPY.US" if market == "US" else "2800.HK"))
                elif policy == "aggressive":
                    frame["allocation_weight"] = float(s == "QQQ.US")
                elif policy == "equal":
                    frame["allocation_weight"] = (
                        (0.2 if s in rules["members"] else 0)
                        if market == "US"
                        else (0.08 if s in rules["members"] else 0)
                    )
            # This is signal/input preparation, not a substitute account simulator.
            module = load_signal(HERE / "signal_engine.py")
            module.MARKET, module.POLICY = market, policy
            target = module.SignalEngine().generate_target_panel(data_map)
            execution_target = target.shift(1).fillna(0.0)
            change = execution_target.ne(execution_target.shift(1).fillna(0.0)).any(axis=1)
            mask = {
                str(d.date()) for d in execution_target.index[change] if rules["start"] <= str(d.date()) <= rules["end"]
            }
            mask.update(prepared["monthly_execution"])
            mask = sorted(mask)
            # Bind each policy's role inputs once, shared immutably across costs.
            inputs = out / "policy_inputs" / f"{market}_{window}_{policy}_{retry_mode}"
            inputs.mkdir(parents=True)
            sources = []
            hashes = {}
            for symbol, frame in data_map.items():
                path = inputs / (symbol + ".csv")
                frame.to_csv(path)
                hashes[str(path)] = sha(path)
                columns = {
                    k: k
                    for k in [
                        "total_return",
                        "month_end",
                        "allocation_weight",
                        "pool_member",
                        "active",
                        "riskadj_score",
                        "max7_score",
                        "salience_score",
                    ]
                }
                sources.append({"symbol": symbol, "type": "csv", "path": str(path), "columns": columns})
            save(inputs / "manifest.json", {"input_hashes": hashes, "rebalance_mask": mask})
            target.to_csv(inputs / "expected_unshifted_targets.csv")
            for cost, fees in protocol["costs"].items():
                for claim in protocol["claim_cases"]:
                    parent_key = f"{market}_{window}_{policy}_{cost}_{claim}"
                    key = f"{parent_key}_{retry_mode}"
                    row = {
                        "key": key,
                        "market": market,
                        "window": window,
                        "policy": policy,
                        "cost": cost,
                        "claim": claim,
                        "retry_mode": retry_mode,
                        "parent_key": parent_key,
                    }
                    began = time.monotonic()
                    print("START", key, flush=True)
                    try:
                        hypothesis = call(
                            CreateHypothesisTool(),
                            title=key,
                            status="testing",
                            universe=f"equity_{market.lower()}",
                            thesis="Test crypto-source lottery/reversal factors on issuer-admitted equity data through the native cash account.",
                            signal_definition=protocol["rules"].get(policy, rules.get(policy, "core")),
                            data_sources=["local"],
                            skills=["strategy-dev-manager"],
                            invalidation_notes="Retrospective only; no independent OOS; no deployment",
                        )
                        hid = hypothesis["hypothesis"]["hypothesis_id"]
                        row["hypothesis_id"] = hid
                        generated = call(
                            GenerateBacktestConfigTool(),
                            hypothesis_id=hid,
                            start_date=rules["warmup_start"],
                            end_date=rules["end"],
                        )
                        run = Path(generated["run_dir"])
                        row["run_dir"] = str(run)
                        call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                        text = (HERE / "signal_engine.py").read_text()
                        text = re.sub(r"(?m)^POLICY = .+$", f"POLICY = {policy!r}", text)
                        text = re.sub(r"(?m)^MARKET = .+$", f"MARKET = {market!r}", text)
                        ast.parse(text)
                        signal = run / "code/signal_engine.py"
                        signal.write_text(text)
                        registered = call(
                            SdmRegisterTool(),
                            artifact_type="strategy",
                            name=key,
                            hypothesis_id=hid,
                            universe=f"equity_{market.lower()}",
                            source_url="",
                            signal_definition=protocol["rules"].get(policy, rules.get(policy, "core")),
                            entry_rules="Completed month-end close allocation; native next-session-open execution",
                            exit_rules="Monthly allocation change and native terminal liquidation; no signal-close stop",
                            position_sizing=rules["core"],
                            signal_engine_path=str(signal),
                            developer="Local Vibe crypto-to-equity research",
                            model_version=HERE.name,
                            artifact_version=sha(signal),
                            intended_use="Historical research only",
                            limitations="; ".join(protocol["limitations"]),
                        )
                        aid = registered["artifact"]["id"]
                        row["artifact_id"] = aid
                        cfg = read(run / "config.json")
                        prefix = market.lower()
                        cfg.update(
                            codes=sorted(data_map),
                            source="local",
                            interval="1D",
                            initial_cash=rules["initial_cash"],
                            evaluation_start_date=rules["start"],
                            position_adjustment="rebalance",
                            rebalance_mask=mask,
                            leverage=1,
                            equity_max_previous_volume_fraction=0.001,
                            artifact_id=aid,
                            bench_type="initial",
                            cash_rebalance_retry_sessions=protocol["retry_modes"][retry_mode],
                        )
                        cfg.update(
                            {
                                prefix + "_cash_account": True,
                                prefix + "_settlement_dates": prepared["settlement_dates"],
                                prefix + "_corporate_actions": prepared["events"],
                                prefix + "_unknown_cash_claim_value": claim,
                                "slippage_" + prefix: fees["slippage_bps"] / 10000,
                            }
                        )
                        if market == "US":
                            cfg.update(
                                us_whole_shares=True,
                                us_complete_buy_allocation=False,
                                us_commission=fees["US_fee_bps"] / 10000,
                                us_minimum_fee=fees["US_minimum"],
                            )
                        else:
                            cfg.update(
                                hk_require_explicit_lots=True,
                                hk_lot_sizes=prepared["lots"],
                                hk_all_in_fee_bps=fees["HK_fee_bps"],
                                hk_minimum_fee=fees["HK_minimum"],
                            )
                        save(run / "config.json", cfg)
                        bridge = run / "data_bridge.yaml"
                        bridge.write_text(yaml.safe_dump({"sources": sources}))
                        os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                        save(
                            run / "research_provenance.json",
                            {
                                "protocol_sha256": prep["protocol_sha256"],
                                "input_hashes": hashes,
                                "config_sha256": sha(run / "config.json"),
                                "signal_sha256": sha(signal),
                                "bridge_sha256": sha(bridge),
                                "case": row.copy(),
                            },
                        )
                        result = read_json(run_backtest(str(run)))
                        save(run / "backtest_tool_receipt.json", result)
                        row.update(
                            status=result.get("status"), bench=result.get("bench_record"), error=result.get("error")
                        )
                        if result.get("status") == "ok":
                            call(
                                LinkAutopilotBacktestTool(),
                                hypothesis_id=hid,
                                run_dir=str(run),
                                notes="Frozen crypto-source equity factors; historical only",
                            )
                        history = [asdict(b) for b in get_store().get_bench_history(aid)]
                        save(run / "bench_readback.json", history)
                        row["bench_rows"] = len(history)
                        call(SdmStatusTool(), action="detail", artifact_id=aid)
                    except Exception as exc:
                        row.update(status="error", error=str(exc))
                    row["elapsed_seconds"] = round(time.monotonic() - began, 3)
                    rows.append(row)
                    save(out / "accounts.json", rows)
                    print("DONE", key, row["status"], row.get("bench"), row.get("error"), flush=True)
    for path, digest in {**protocol["source_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest, path
    save(
        out / "completion.json",
        {
            "attempts": len(rows),
            "successful_backtests": sum(r["status"] == "ok" for r in rows),
            "bench_rows": sum(r.get("bench_rows", 0) for r in rows),
            "services_changed": 0,
            "orders": 0,
        },
    )


def read_json(text):
    import json

    return json.loads(text)


if __name__ == "__main__":
    main()
