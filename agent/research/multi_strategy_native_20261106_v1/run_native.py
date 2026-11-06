"""Native hypothesis/config/SignalEngine/backtest/link and real bench readback."""

import argparse
from dataclasses import asdict
import json
import os
import re
import sys
from pathlib import Path
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="main_v1")
    args = parser.parse_args()
    p, prep = read(HERE / "protocol.json"), read(HERE / "prepared.json")
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    assert sha(ROOT / "agent/src/quantlib/strategy_allocation.py") == prep["allocator_sha256"]
    for f, d in prep["input_hashes"].items() | prep["source_hashes"].items() | prep["decision_hashes"].items():
        assert sha(f) == d, f
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_DATA_CACHE="false",
        PYTHONDONTWRITEBYTECODE="1",
        MPLCONFIGDIR=str(out / "matplotlib"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store

    receipts = []
    accounts = []

    def call(tool, **kwargs):
        allow_insufficient = kwargs.pop("allow_insufficient", False)
        r = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": r})
        save(out / "tool_receipts.json", receipts)
        if r.get("status") != "ok":
            assert allow_insufficient and "insufficient shared dates/assets (need at least 5 per day)" in r.get(
                "error", ""
            ), r
        return r

    call(SdmStatusTool(), action="list")
    diagnostics = {}
    for market in p["markets"]:
        for name in ["mom6", "mom4", "vol60", "corr4"]:
            fdir = HERE / "inputs" / market / "factors"
            diagnostics[market + "_" + name] = call(
                FactorAnalysisTool(),
                allow_insufficient=True,
                factor_csv=str(fdir / (name + ".csv")),
                return_csv=str(fdir / "returns.csv"),
                output_dir=str(out / "factor" / market / name),
                n_groups=3,
            )
    save(HERE / "factor_results.json", diagnostics)
    template = (HERE / "signal_template.py").read_text()
    manifest = {r["symbol"]: r for r in prep["prices"]}
    for market, c in p["markets"].items():
        for name in c["names"]:
            fixed = None
            codes = prep["markets"][market]["all_symbols"]
            for cost, fee in c["costs"].items():
                for claim in c["claim_cases"]:
                    key = f"{market}_{name}_{cost}_{claim}"
                    h = call(
                        CreateHypothesisTool(),
                        title=key,
                        thesis="Frozen multi-strategy allocation versus equalweight, standalone controls and strongbenchmark",
                        status="testing",
                        universe=market + " cash equity",
                        signal_definition=p["rules"].get(name, "Standalone sleeve control"),
                        data_sources=["local"],
                        skills=["factor-research", "strategy-dev-manager"],
                        invalidation_notes=p["scope"],
                    )["hypothesis"]
                    hid = h["hypothesis_id"]
                    g = call(
                        GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=c["warmup_start"], end_date=c["end"]
                    )
                    run = Path(g["run_dir"])
                    call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                    mode = "SLEEVE_" + str(c["sleeves"].index(name)) if name in c["sleeves"] else name
                    signal = run / "code/signal_engine.py"
                    signal.write_text(
                        re.sub(
                            r"(?m)^BUDGET = .+$",
                            "BUDGET = " + str(c["budget"]),
                            re.sub(
                                r"(?m)^N = .+$",
                                "N = " + str(c["n"]),
                                re.sub(r"(?m)^MODE = .+$", "MODE = " + repr(mode), template),
                            ),
                        )
                    )
                    art = call(
                        SdmRegisterTool(),
                        artifact_type="strategy",
                        name="native_multi_" + key,
                        universe=market + " fixed cohort",
                        hypothesis_id=hid,
                        source_url=p["source_url"],
                        signal_definition=p["rules"].get(name, "Standalone sleeve control"),
                        entry_rules="Monthly lastclose targets, next open",
                        exit_rules="Monthly replacement and terminal liquidation",
                        position_sizing=p["execution"],
                        signal_engine_path=str(signal),
                        developer="Local native source adaptation",
                        model_version=HERE.name,
                        artifact_version=sha(signal),
                        intended_use="Historical comparison",
                        limitations=p["scope"],
                    )["artifact"]
                    bridge_rows = []
                    (run / "input").mkdir()
                    for s in codes:
                        f = pd.read_csv(manifest[s]["path"])
                        f["control_weight"] = fixed.get(s, 0.0) if fixed else 0.0
                        path = run / "input" / (s + ".csv")
                        f.to_csv(path, index=False)
                        bridge_rows.append(
                            {
                                "symbol": s,
                                "type": "csv",
                                "path": str(path),
                                "columns": {
                                    k: k
                                    for k in [
                                        "sleeve_0",
                                        "sleeve_1",
                                        "sleeve_2",
                                        "nav_0",
                                        "nav_1",
                                        "nav_2",
                                        "allocation_decision",
                                    ]
                                },
                            }
                        )
                    bridge = run / "data_bridge.yaml"
                    bridge.write_text(yaml.safe_dump({"sources": bridge_rows}))
                    os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                    config = read(run / "config.json")
                    prefix = market.lower()
                    config.update(
                        codes=codes,
                        source="local",
                        initial_cash=c["initial_cash"],
                        evaluation_start_date=c["start"],
                        position_adjustment="rebalance",
                        rebalance_mask=[
                            d for d in prep["calendars"][market]["monthly_execution"] if c["start"] <= d <= c["end"]
                        ],
                        leverage=1,
                        artifact_id=art["id"],
                        bench_type="initial",
                    )
                    config.update(
                        {
                            prefix + "_cash_account": True,
                            prefix + "_settlement_dates": prep["calendars"][market]["settlement_dates"],
                            prefix + "_corporate_actions": [e for e in prep["events"][market] if e["symbol"] in codes],
                            prefix + "_unknown_cash_claim_value": claim,
                            "slippage_" + prefix: float(fee["slippage_bps"]) / 10000,
                        }
                    )
                    if market == "US":
                        config.update(
                            us_whole_shares=True,
                            us_complete_buy_allocation=True,
                            us_commission=float(fee["fee_bps"]) / 10000,
                            us_minimum_fee=float(fee["minimum_fee"]),
                        )
                    else:
                        config.update(
                            hk_require_explicit_lots=True,
                            hk_lot_sizes={s: prep["hk_lots"][s] for s in codes},
                            hk_all_in_fee_bps=float(fee["fee_bps"]),
                            hk_minimum_fee=float(fee["minimum_fee"]),
                            equity_max_previous_volume_fraction=0.001,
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
                        "agent/src/quantlib/strategy_allocation.py",
                        "agent/src/factors/zoo/academic/high52w.py",
                        "agent/src/factors/zoo/core/momentum_252_21.py",
                    ]
                    save(
                        run / "research_provenance.json",
                        {
                            "protocol_path": str(HERE / "protocol.json"),
                            "protocol_sha256": sha(HERE / "protocol.json"),
                            "prepared_sha256": sha(HERE / "prepared.json"),
                            "config_sha256": sha(run / "config.json"),
                            "signal_sha256": sha(signal),
                            "bridge_sha256": sha(bridge),
                            "source_sha256": {f: sha(ROOT / f) for f in files},
                            "inputs": {r["path"]: sha(r["path"]) for r in bridge_rows},
                            "candidate": {
                                "mode": mode,
                                "name": name,
                                "market": market,
                                "weights": fixed or {},
                                "n": c["n"],
                                "budget": c["budget"],
                            },
                        },
                    )
                    print("START", key, flush=True)
                    res = json.loads(run_backtest(str(run)))
                    save(run / "backtest_tool_receipt.json", res)
                    if res.get("status") == "ok":
                        call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=p["scope"])
                    benches = [asdict(x) for x in get_store().get_bench_history(art["id"])]
                    save(run / "bench_readback.json", benches)
                    row = {
                        "key": key,
                        "market": market,
                        "name": name,
                        "cost": cost,
                        "claim": claim,
                        "run_dir": str(run),
                        "status": res.get("status"),
                        "bench": res.get("bench_record"),
                        "bench_rows": len(benches),
                        "artifact_id": art["id"],
                        "hypothesis_id": hid,
                    }
                    accounts.append(row)
                    save(out / "accounts.json", accounts)
                    print("DONE", key, row["status"], row["bench"], flush=True)
    save(out / "batch_receipt.json", {"native_runs": len(accounts), "orders_submitted": 0})


if __name__ == "__main__":
    main()
