"""Native SDM -> hypothesis -> scaffold -> backtest -> link -> bench readback."""

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import pandas as pd
import yaml
from capture_sources import HERE, ROOT, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--names", nargs="+")
    parser.add_argument("--costs", nargs="+", default=["standard", "stress"])
    args = parser.parse_args()
    prepared = json.loads((HERE / "prepared.json").read_text())
    protocol_path = Path(prepared["protocol_path"])
    assert sha(protocol_path) == prepared["protocol_sha256"]
    p = json.loads(protocol_path.read_text())
    for file, digest in prepared["sources"].items():
        assert sha(file) == digest, file
    manifest = {r["symbol"]: r for r in prepared["prices"]}
    for row in manifest.values():
        assert sha(row["path"]) == row["sha256"]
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
    sys.dont_write_bytecode = True
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store

    assert get_store().db_path == out / "strategy_store.db"
    receipts = []
    accounts = []

    def call(tool, **kwargs):
        r = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": r})
        save(out / "tool_receipts.json", receipts)
        if r.get("status") != "ok":
            raise ValueError(r)
        return r

    call(SdmStatusTool(), action="list")
    candidates = {c["id"]: dict(c, mode=c["id"].split("_")[0], weights={}) for c in p["candidates"]}
    for name, weights in p["markets"]["US"]["controls"].items():
        candidates[name + "_US"] = {
            "id": name + "_US",
            "market": "US",
            "mode": "FIXED",
            "symbols": list(weights),
            "weights": weights,
            "source_id": "incumbent_or_simple_control",
        }
    hk_members = prepared["hk_members"]
    candidates.update(
        {
            "INCUMBENT_RISK_MOMENTUM_80_HK": {
                "id": "INCUMBENT_RISK_MOMENTUM_80_HK",
                "market": "HK",
                "mode": "INCUMBENT",
                "symbols": hk_members,
                "weights": {},
                "source_id": "existing_local_strategy",
            },
            "FIXED_TEN_EQUAL_80_HK": {
                "id": "FIXED_TEN_EQUAL_80_HK",
                "market": "HK",
                "mode": "FIXED",
                "symbols": hk_members,
                "weights": {s: 0.08 for s in hk_members},
                "source_id": "simple_control",
            },
            "2800_FULL_HK": {
                "id": "2800_FULL_HK",
                "market": "HK",
                "mode": "FIXED",
                "symbols": ["2800.HK"],
                "weights": {"2800.HK": 1},
                "source_id": "simple_control",
            },
            "2800_80_HK": {
                "id": "2800_80_HK",
                "market": "HK",
                "mode": "FIXED",
                "symbols": ["2800.HK"],
                "weights": {"2800.HK": 0.8},
                "source_id": "simple_control",
            },
        }
    )
    template = (HERE / "signal_template.py").read_text()
    catalog = {r["id"]: r for r in json.loads((HERE / "source_catalog.json").read_text())["schemes"]}
    for name in args.names or candidates:
        candidate = candidates[name]
        market = candidate["market"]
        contract = p["markets"][market]
        calendar = prepared["calendars"][market]
        for cost in args.costs:
            for claim in contract["claim_cases"]:
                key = f"{name}_{cost}_{claim}"
                mode = candidate["mode"]
                codes = sorted(candidate["symbols"])
                notes = "Frozen source/account adaptation; previously seen history. HK current-lot/unknown-dividend scenario is not verified historical brokerage execution. No deployment permission."
                source = catalog.get(candidate["source_id"])
                h = call(
                    CreateHypothesisTool(),
                    title=key,
                    thesis="Test frozen complete source strategy against matched incumbent and simple controls.",
                    status="testing",
                    universe=market + " cash equity / ETF",
                    signal_definition=p["rules"].get(
                        mode, contract.get("incumbent", "Frozen monthly control allocations")
                    ),
                    data_sources=["local"],
                    skills=["strategy-dev-manager"],
                    invalidation_notes=notes,
                )["hypothesis"]
                hid = h["hypothesis_id"]
                generated = call(
                    GenerateBacktestConfigTool(),
                    hypothesis_id=hid,
                    start_date=contract["warmup_start"],
                    end_date=contract["end"],
                )
                run = Path(generated["run_dir"])
                call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                signal = run / "code/signal_engine.py"
                signal.write_text(template.replace('MODE = "FABER"', "MODE = " + repr(mode)))
                artifact = call(
                    SdmRegisterTool(),
                    artifact_type="strategy",
                    name=f"native_{args.batch}_{key}",
                    universe=market + " " + ",".join(codes),
                    source_paper=source["title"] if source else candidate["source_id"],
                    source_url=source["url"] if source else "",
                    hypothesis_id=hid,
                    signal_definition=p["rules"].get(mode, notes),
                    entry_rules=p["rules"].get(mode, "Frozen monthly control targets"),
                    exit_rules="Frozen target reductions; final native liquidation with costs.",
                    position_sizing=json.dumps(p["execution"]),
                    signal_engine_path=str(signal),
                    developer="Local independent implementation on native Vibe engine",
                    model_version="source_strategy_rd_20261106_v1",
                    artifact_version=sha(signal),
                    intended_use="Historical research only",
                    limitations=notes,
                )["artifact"]
                data_dir = run / "input"
                data_dir.mkdir()
                inputs = {}
                bridge_sources = []
                for symbol in codes:
                    frame = pd.read_csv(manifest[symbol]["path"])
                    frame["allocation_weight"] = candidate["weights"].get(symbol, 0.0)
                    frame["selection_role"] = 1 if symbol == "SPY.US" else 0
                    file = data_dir / f"{symbol}.csv"
                    frame.to_csv(file, index=False)
                    inputs[str(file)] = sha(file)
                    columns = {
                        k: k
                        for k in [
                            "total_return",
                            "month_end",
                            "quarter_decision",
                            "turn_next",
                            "allocation_weight",
                            "selection_role",
                        ]
                    }
                    bridge_sources.append({"symbol": symbol, "type": "csv", "path": str(file), "columns": columns})
                bridge = run / "data_bridge.yaml"
                bridge.write_text(yaml.safe_dump({"sources": bridge_sources}))
                os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                if mode == "TURN":
                    mask = sorted(set(calendar["turn_entries"]) | set(calendar["turn_exits"]))
                elif mode == "PAIRED":
                    mask = calendar["quarter_execution"]
                else:
                    mask = calendar["monthly_execution"]
                mask = [d for d in mask if contract["start"] <= d <= contract["end"]]
                c = contract["costs"][cost]
                config = json.loads((run / "config.json").read_text())
                config.update(
                    codes=codes,
                    source="local",
                    initial_cash=contract["initial_cash"],
                    evaluation_start_date=contract["start"],
                    position_adjustment="rebalance",
                    rebalance_mask=mask,
                    leverage=1,
                    equity_max_previous_volume_fraction=0.001,
                    artifact_id=artifact["id"],
                    bench_type="initial",
                )
                prefix = market.lower()
                config.update(
                    {
                        prefix + "_cash_account": True,
                        prefix + "_settlement_dates": calendar["settlement_dates"],
                        prefix + "_corporate_actions": [e for e in prepared["events"][market] if e["symbol"] in codes],
                        prefix + "_unknown_cash_claim_value": claim,
                        "slippage_" + prefix: c["slippage_bps"] / 10000,
                    }
                )
                if market == "US":
                    config.update(
                        us_whole_shares=True,
                        us_complete_buy_allocation=False,
                        us_commission=c["fee_bps"] / 10000,
                        us_minimum_fee=c["minimum_fee"],
                    )
                else:
                    config.update(
                        hk_require_explicit_lots=True,
                        hk_lot_sizes={s: prepared["hk_lots"][s] for s in codes},
                        hk_all_in_fee_bps=c["fee_bps"],
                        hk_minimum_fee=c["minimum_fee"],
                    )
                save(run / "config.json", config)
                native_files = [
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
                        "protocol_path": str(protocol_path),
                        "protocol_sha256": sha(protocol_path),
                        "prepared_sha256": sha(HERE / "prepared.json"),
                        "config_sha256": sha(run / "config.json"),
                        "signal_sha256": sha(signal),
                        "bridge_sha256": sha(bridge),
                        "source_sha256": {f: sha(ROOT / f) for f in native_files},
                        "inputs": inputs,
                        "independent_oos": False,
                        "deployment_authorized": False,
                        "candidate": candidate,
                    },
                )
                print("START " + key, flush=True)
                result = json.loads(run_backtest(str(run)))
                save(run / "backtest_tool_receipt.json", result)
                if result.get("status") == "ok":
                    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=notes)
                bench = [asdict(b) for b in get_store().get_bench_history(artifact["id"])]
                save(run / "bench_readback.json", bench)
                detail = call(SdmStatusTool(), action="detail", artifact_id=artifact["id"])
                save(run / "sdm_detail.json", detail)
                row = {
                    "key": key,
                    "name": name,
                    "market": market,
                    "mode": mode,
                    "cost": cost,
                    "claim": claim,
                    "run_dir": str(run),
                    "status": result.get("status"),
                    "bench": result.get("bench_record"),
                    "bench_rows": len(bench),
                    "artifact_id": artifact["id"],
                    "hypothesis_id": hid,
                }
                accounts.append(row)
                save(out / "accounts.json", accounts)
                print("DONE " + json.dumps(row), flush=True)
    save(
        out / "batch_receipt.json",
        {"accounts": accounts, "native_backtest_calls": len(accounts), "orders_submitted": 0, "research_only": True},
    )


if __name__ == "__main__":
    main()
