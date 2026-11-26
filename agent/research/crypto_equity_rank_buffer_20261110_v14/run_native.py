"""One fixed native entry-feasibility hypothesis;unchanged parent alpha."""

import argparse
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
from common import HERE, ROOT, read, save, sha
from build_signal import build_signal


def main():
    import yaml

    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--protocol", default="protocol.json")
    args = parser.parse_args()
    p = read(HERE / args.protocol)
    prepared = read(HERE / "runtime/inputs_v1/prepared.json")
    assert sha(HERE / "runtime/inputs_v1/prepared.json") == read(HERE / "preparation.json")["prepared_sha256"]
    paths = prepared["path_map"]
    for file, d in {**p["source_hashes"], **prepared["input_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == d, file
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

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    save(out / "protocol.json", p)
    save(out / "input_preparation.json", prepared)
    save(out / "isolation.json", {"isolated": True, "db": str(get_store().db_path)})
    receipts = []
    rows = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result

    call(SdmStatusTool(), action="list")
    for parent in p["parents"]:
        for method in p["methods"]:
            market = parent["market"]
            key = f"{market}_{parent['window']}_{method}_{parent['cost']}_{parent['claim']}"
            row = {k: parent[k] for k in ["market", "window", "cost", "claim", "retry_mode"]}
            row.update(key=key, policy=method, parent_key=parent["key"], parent_run_dir=parent["run_dir"])
            print("START", key, flush=True)
            try:
                cfg = read(Path(parent["run_dir"]) / "config.json")
                hid = call(
                    CreateHypothesisTool(),
                    title=key,
                    status="testing",
                    universe="equity_" + market.lower(),
                    thesis="Test fixed topK entry/2K incumbent exit buffer,alone and with native minimum-lot feasibility,for higher HK net returns and complete campaign win.",
                    signal_definition=p["rules"],
                    data_sources=["local"],
                    skills=["strategy-dev-manager"],
                    invalidation_notes="allhistoryobserved;noindependentOOS/deployment",
                )["hypothesis"]["hypothesis_id"]
                row["hypothesis_id"] = hid
                generated = call(
                    GenerateBacktestConfigTool(),
                    hypothesis_id=hid,
                    start_date=cfg["start_date"],
                    end_date=cfg["end_date"],
                )
                run = Path(generated["run_dir"])
                row["run_dir"] = str(run)
                call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                code = build_signal((Path(parent["run_dir"]) / "code/signal_engine.py").read_text(), method, p["budget"])
                ast.parse(code)
                signal = run / "code/signal_engine.py"
                signal.write_text(code)
                aid = call(
                    SdmRegisterTool(),
                    artifact_type="strategy",
                    name=key,
                    hypothesis_id=hid,
                    universe="equity_" + market.lower(),
                    signal_definition=p["rules"],
                    entry_rules="Completedclose decision,native nextopen",
                    exit_rules="Monthly actualheld policy: buffer keepsranks<=2K withmax1electivereplacement;off/feasible originaldrop1;forcedineligibility/endclose native",
                    position_sizing=f"equal;HK3slots80%;rankbuffer={method};whole shares/boardlots,cash,capacity,no leverage",
                    signal_engine_path=str(signal),
                    developer="Local rank admission/exit hysteresis with native affordability factorial;not crypto signal/profit reproduction",
                    model_version=HERE.name,
                    artifact_version=sha(signal),
                    intended_use="historical research only",
                    limitations="; ".join(p["limitations"]),
                )["artifact"]["id"]
                row["artifact_id"] = aid
                cfg.update(artifact_id=aid, bench_type="initial", equity_profit_guard=False, entry_feasibility=method in {"feasible", "combined"}, entry_feasibility_slot_weight=.8/3)
                save(run / "config.json", cfg)
                bridge_data = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())
                for source in bridge_data["sources"]:
                    source["path"] = paths[source["path"]]
                    assert "entry_adx14" in source["columns"]
                bridge = run / "data_bridge.yaml"
                bridge.write_text(yaml.safe_dump(bridge_data))
                os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                save(
                    run / "research_provenance.json",
                    {
                        "protocol_sha256": sha(HERE / args.protocol),
                        "config_sha256": sha(run / "config.json"),
                        "signal_sha256": sha(signal),
                        "bridge_sha256": sha(bridge),
                        "input_hashes": {s["path"]: sha(s["path"]) for s in bridge_data["sources"]},
                        "case": row.copy(),
                    },
                )
                result = json.loads(run_backtest(str(run)))
                save(run / "backtest_tool_receipt.json", result)
                row.update(status=result["status"], bench=result.get("bench_record"), error=result.get("error"))
                if result["status"] == "ok":
                    call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=p["rules"])
                history = [asdict(x) for x in get_store().get_bench_history(aid)]
                save(run / "bench_readback.json", history)
                row["bench_rows"] = len(history)
                call(SdmStatusTool(), action="detail", artifact_id=aid)
                if method == "off" and result["status"] == "ok":
                    parity = {
                        name: sha(run / "artifacts" / name) == sha(Path(parent["run_dir"]) / "artifacts" / name)
                        for name in p["financial_parity_files"]
                    }
                    save(run / "parent_parity.json", parity)
                    row["financial_parity"] = all(parity.values())
                if method == "feasible" and result["status"] == "ok":
                    reference = next(r for r in p["replicated_feasibility_controls"] if all(r[k] == parent[k] for k in ["window", "cost", "claim"]))
                    parity = {name: sha(run / "artifacts" / name) == sha(Path(reference["run_dir"]) / "artifacts" / name)
                              for name in p["financial_parity_files"]}
                    save(run / "feasibility_replication_parity.json", parity)
                    row["replication_parity"] = all(parity.values())
                    row["replication_reference_run"] = reference["run_dir"]
            except Exception as exc:
                row.update(status="error", error=str(exc))
            rows.append(row)
            save(out / "accounts.json", rows)
            print("DONE", key, row["status"], row.get("error"), flush=True)
    for file, d in {**p["source_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == d, file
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
