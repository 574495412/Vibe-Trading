"""Run actual native hypotheses/configs/engines/SQLite benches in isolation."""
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

import yaml

from common import HERE, ROOT, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    expected = {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"]}
    for file, digest in expected.items():
        assert sha(file) == digest, file
    out = HERE / "runtime/accounts_v1"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), VIBE_TRADING_DATA_CACHE="false", MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store

    store = get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    receipts, rows = [], []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result

    call(SdmStatusTool(), action="list")
    for case in p["cases"]:
        row = {k: case[k] for k in ["key", "kind", "market", "window", "policy", "cost", "tax", "claim"]}
        if "control_for" in case:
            row["control_for"] = case["control_for"]
        print("START", row["key"], flush=True)
        try:
            config = dict(case["config"])
            hid = call(CreateHypothesisTool(), title=case["key"], status="testing", universe="equity_" + case["market"].lower(),
                thesis="Complete fixed ADX entry, minimum-lot feasibility and rank-buffer mechanism interactions under causal dividend/cash contracts.",
                signal_definition=p["conditional_hypotheses"],
                data_sources=["local"], skills=["strategy-dev-manager"], invalidation_notes="Repeatedly observed history; no independent validation; unknown events fail-if-held")['hypothesis']['hypothesis_id']
            row["hypothesis_id"] = hid
            generated = call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=config["start_date"], end_date=config["end_date"])
            run = Path(generated["run_dir"])
            row["run_dir"] = str(run)
            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
            code = Path(case["signal_path"]).read_text()
            ast.parse(code)
            signal = run / "code/signal_engine.py"
            signal.write_text(code)
            aid = call(SdmRegisterTool(), artifact_type="strategy", name=case["key"], hypothesis_id=hid,
                universe="equity_" + case["market"].lower(), signal_definition=p["conditional_hypotheses"],
                entry_rules="Previous-close rank and ADX>=25 for new entries; native current-open whole-lot entry planning, eligible held exempt", exit_rules="Monthly actual-holdings selector, optional rank2K holding buffer, native terminal close",
                position_sizing="Three fixed slots,80%; native cash/board lots/T2/capacity/TTL5", signal_engine_path=str(signal),
                developer="Local native minimum-lot feasibility and holding buffer re-evaluation", model_version=HERE.name, artifact_version=sha(signal),
                intended_use="historical research only", limitations=p["admission"] + "; " + p["old_legacy_accounts"])['artifact']['id']
            row["artifact_id"] = aid
            config.update(artifact_id=aid, bench_type="initial")
            save(run / "config.json", config)
            bridge = run / "data_bridge.yaml"
            bridge.write_text(yaml.safe_dump(case["bridge"]))
            os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
            save(run / "research_provenance.json", {"protocol_sha256": sha(HERE / "protocol.json"),
                "config_sha256": sha(run / "config.json"), "signal_sha256": sha(signal), "bridge_sha256": sha(bridge),
                "input_hashes": {s["path"]: sha(s["path"]) for s in case["bridge"]["sources"]}, "case": row.copy()})
            result = json.loads(run_backtest(str(run)))
            save(run / "backtest_tool_receipt.json", result)
            row.update(status=result["status"], bench=result.get("bench_record"), error=result.get("error"))
            if result["status"] == "ok":
                call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes="Corrected native historical evidence; not independent OOS or deployment")
            history = [asdict(x) for x in store.get_bench_history(aid)]
            save(run / "bench_readback.json", history)
            row["bench_rows"] = len(history)
            if case["kind"] == "legacy_replication" and result["status"] == "ok":
                row["parity"] = {name: sha(run / "artifacts" / name) == sha(Path(case["parent_run_dir"]) / "artifacts" / name)
                                 for name in p["financial_parity_files"]}
                row["financial_parity"] = all(row["parity"].values())
                save(run / "parent_parity.json", row["parity"])
            call(SdmStatusTool(), action="disable", artifact_id=aid, reason="Historical research pending source/cash/gate reconciliation; independent validation absent; raw factor stability gates failed")
            detail = call(SdmStatusTool(), action="detail", artifact_id=aid)
            row["lifecycle_status"] = store.get_artifact(aid).status.value
            row["detail_bench_rows"] = len(detail["bench_history"])
        except Exception as exc:
            row.update(status="error", error=str(exc))
        rows.append(row)
        save(out / "accounts.json", rows)
        print("DONE", row["key"], row["status"], row.get("error"), flush=True)
    for file, digest in expected.items():
        assert sha(file) == digest, file
    save(HERE / "results.json", {"accounts": rows, "new_investment_candidates": 2,
         "corrected_historical_performance": "PENDING_ARTIFACT_RECONCILIATION", "no_orders_or_service_changes": True})
    print("FINISHED", len(rows), sum(r["status"] == "ok" for r in rows), flush=True)


if __name__ == "__main__":
    main()
