"""Native account follow-up selected from the documented diagnostic gate."""

import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys

import numpy as np
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / "runtime/hk_acceleration_v1"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
                      VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
                      VIBE_TRADING_DATA_CACHE="false", MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from prepare import compute_scores, load_inputs
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    parent = read(HERE / "runtime/main_v1/prepared.json")
    protocol = read(HERE / "protocol.json")
    close, eligible, _, cfg, raw, inputs = load_inputs("HK")
    score = compute_scores(close, eligible, protocol)["core_momentum_acceleration_231_21"]
    calendar = parent["markets"]["HK"]["calendars"]["21"]
    import pandas as pd
    decisions = pd.to_datetime(calendar["decisions"])
    source_rows = []
    for symbol, frame in raw.items():
        frame = frame[["open", "high", "low", "close", "volume"]].copy()
        frame["score_21_acceleration"] = score[symbol].reindex(decisions).reindex(frame.index) if symbol in score else np.nan
        frame["decision_21"] = frame.index.isin(decisions).astype(int)
        path = out / "inputs" / f"{symbol}.csv"
        path.parent.mkdir(exist_ok=True)
        frame.to_csv(path, index_label="date")
        source_rows.append({"symbol": symbol, "type": "csv", "path": str(path),
                            "columns": {"score_21_acceleration": "score_21_acceleration", "decision_21": "decision_21"}})
    bridge = out / "data_bridge.yaml"
    bridge.write_text(yaml.safe_dump({"sources": source_rows}))
    os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
    follow_protocol = HERE / "protocol_hk_acceleration.json"
    source_paths = [HERE / "signal_engine.py", Path(__file__), follow_protocol, ROOT / "agent/backtest/engines/base.py",
                    ROOT / "agent/backtest/engines/global_equity.py", ROOT / "agent/backtest/engines/us_cash_account.py"]
    save(out / "manifest.json", {"protocol_sha256": sha(follow_protocol), "input_hashes": inputs,
                                 "score_sources": parent["source_and_input_hashes"],
                                 "source_hashes": {str(p): sha(p) for p in source_paths},
                                 "bridge_inputs": {s["path"]: sha(s["path"]) for s in source_rows}})
    receipts, accounts = [], []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result

    for cost in ("standard", "stress"):
        for claim in ("gross", "zero"):
            key = f"HK_21_acceleration_{cost}_{claim}"
            hid = call(CreateHypothesisTool(), title=key, thesis=read(follow_protocol)["selection"], status="testing",
                       universe="equity_hk", signal_definition=read(follow_protocol)["rule"], data_sources=["local"],
                       skills=["factor-research", "strategy-dev-manager"])["hypothesis"]["hypothesis_id"]
            run = Path(call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=cfg["start_date"], end_date=cfg["end_date"])["run_dir"])
            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
            signal = (HERE / "signal_engine.py").read_text()
            for name, value in {"SCORE_FIELD": "score_21_acceleration", "TOP_K": 3, "BUDGET": 0.8}.items():
                signal = re.sub(rf"(?m)^{name} = .+$", f"{name} = {value!r}", signal)
            ast.parse(signal)
            signal_file = run / "code/signal_engine.py"
            signal_file.write_text(signal)
            art = call(SdmRegisterTool(), artifact_type="strategy", name=key, universe="equity_hk", hypothesis_id=hid,
                       signal_definition=read(follow_protocol)["rule"], entry_rules="21 actual sessions, prior close, next open",
                       exit_rules="Rebalance, corporate actions and terminal liquidation", position_sizing="Top3 at 80% gross, native HK cash",
                       signal_engine_path=str(signal_file), developer="Local selected HK acceleration research",
                       model_version=HERE.name, artifact_version=sha(signal_file), intended_use="Historical exploratory follow-up",
                       limitations=read(follow_protocol)["qualification"])["artifact"]
            config = dict(cfg)
            scale = 1 if cost == "standard" else 2
            config.update(artifact_id=art["id"], bench_type="initial", rebalance_mask=calendar["executions"],
                          hk_unknown_cash_claim_value=claim, hk_all_in_fee_bps=cfg["hk_all_in_fee_bps"] * scale,
                          hk_minimum_fee=cfg["hk_minimum_fee"] * scale, slippage_hk=cfg["slippage_hk"] * scale)
            save(run / "config.json", config)
            (run / "data_bridge.yaml").write_bytes(bridge.read_bytes())
            save(run / "research_provenance.json", {"config_sha256": sha(run / "config.json"), "signal_sha256": sha(signal_file),
                                                    "bridge_sha256": sha(run / "data_bridge.yaml"), "protocol_sha256": sha(follow_protocol)})
            result = json.loads(run_backtest(str(run)))
            save(run / "backtest_tool_receipt.json", result)
            if result["status"] == "ok":
                call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes="Selected after diagnostic screening, not OOS")
            benches = [asdict(b) for b in get_store().get_bench_history(art["id"])]
            save(run / "bench_readback.json", benches)
            accounts.append({"key": key, "market": "HK", "horizon": 21, "policy": "acceleration", "cost": cost, "claim": claim,
                             "run_dir": str(run), "status": result["status"], "bench": result.get("bench_record"),
                             "artifact_id": art["id"], "hypothesis_id": hid, "bench_rows": len(benches)})
            save(out / "accounts.json", accounts)
            print("FOLLOWUP", key, result["status"], result.get("bench_record"), flush=True)
    import sqlite3
    from verify import audit_account
    results = []
    with sqlite3.connect((out / "strategy_store.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        for row in accounts:
            results.append(audit_account(row, parent["markets"]["HK"], protocol, db))
    save(out / "verification.json", {"accounts": results, "selected_after_diagnostics": True, "independent_oos": False})
    save(HERE / "hk_acceleration_results.json", {"accounts": results, "selected_after_diagnostics": True, "independent_oos": False})


if __name__ == "__main__":
    main()
