"""Run the owning hypothesis/config/SignalEngine/backtest/bench calibration."""
from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path

from common import HERE,ROOT,read,save,sha


def main():
    prep = read(HERE / "runtime/inputs_v1/prepared.json")
    protocol = read(HERE / "protocol.json")
    assert prep["protocol_sha256"] == sha(HERE / "protocol.json")
    for path,digest in prep["source_owner_sha256"].items(): assert sha(path) == digest
    out = HERE / "runtime/accounts_v1"
    out.mkdir(exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/"hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/"strategy_store.db"),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_DATA_CACHE="false",MPLCONFIGDIR=str(out/"matplotlib"))
    from src.config.accessor import reset_env_config,get_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    assert Path(get_env_config().paths.vibe_trading_hypotheses_path) == out/"hypotheses.json"
    assert get_store().db_path.resolve() == (out/"strategy_store.db").resolve()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool,ScaffoldSignalEngineTool,LinkAutopilotBacktestTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.backtest_tool import run_backtest
    receipts,accounts = [],[]
    def call(tool,**arguments):
        result = json.loads(tool.execute(**arguments))
        receipts.append(dict(tool=tool.name,arguments=arguments,result=result))
        save(out/"tool_receipts.json",receipts)
        if result.get("status") != "ok": raise RuntimeError(result)
        return result
    source_owners = dict(prep["source_owner_sha256"])
    source_owners.update({str(p):sha(p) for p in (HERE/"protocol.json",Path(__file__),HERE/"signal_engine.py")})
    save(out/"batch_manifest.json",dict(prepared_sha256=sha(HERE/"runtime/inputs_v1/prepared.json"),source_hashes=source_owners,
        planned_accounts=24,retrospective_accounting_calibration=True,strategy_return_evidence_claimed=False))
    for parent in protocol["events"]:
        item = prep["cases"][parent]
        assert sha(item["bridge"]) == item["bridge_sha256"] and sha(item["base_config"]) == item["base_config_sha256"]
        for path,digest in item["input_hashes"].items(): assert sha(path) == digest
        for mode in protocol["contract_modes"]:
            for cost in protocol["costs"]:
                for claim in protocol["claim_scenarios"]:
                    key = "_".join((parent,mode,cost,claim))
                    row = dict(key=key,parent=parent,mode=mode,cost=cost,claim=claim)
                    print("START",key,flush=True)
                    artifact_id = None
                    try:
                        hypo = call(CreateHypothesisTool(),title=key,status="testing",universe="equity_us",
                            thesis="Retrospective source-contract calibration: exact 1:1 stock transfer and conditional pre-open completion clock; not a new alpha or investment-return experiment.",
                            signal_definition="Fixed prior-close parent buy before known historical event, half-budget, no child selection; native received-sleeve sale",
                            data_sources=["local"],skills=["strategy-dev-manager"],invalidation_notes="Any quantity, buying-power or financial default-off mismatch rejects the extension")
                        hid = hypo["hypothesis"]["hypothesis_id"]
                        base = read(item["base_config"])
                        generated = call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date=base["start_date"],end_date=base["end_date"])
                        run = Path(generated["run_dir"])
                        row.update(hypothesis_id=hid,run_dir=str(run))
                        call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
                        signal_file = run/"code/signal_engine.py"
                        signal_file.write_bytes((HERE/"signal_engine.py").read_bytes())
                        artifact = call(SdmRegisterTool(),artifact_type="strategy",name=key,hypothesis_id=hid,universe="equity_us",
                            source_url=item["event"]["completion_source"],signal_definition="Historical accounting calibration, not alpha",
                            entry_rules="Fixed retrospective pre-event parent buy from prior-close signal",exit_rules="Native next-session sale of delivered shares",
                            position_sizing="50 percent target budget, native whole shares and cash",signal_engine_path=str(signal_file),
                            developer="Local native source-contract research",model_version=HERE.name,artifact_version=sha(signal_file),
                            intended_use="Accounting calibration only",limitations="Fixed hindsight event windows; no annualized investment-performance interpretation; no broker delivery certification")
                        artifact_id = artifact["artifact"]["id"]
                        row["artifact_id"] = artifact_id
                        cfg = deepcopy(base)
                        cfg.update(artifact_id=artifact_id,bench_type="initial",us_unknown_cash_claim_value=claim)
                        cfg["us_corporate_actions"][0]["us_sourced_stock_successor_contract"] = mode == "source_checked"
                        scale = 1 if cost == "standard" else protocol["stress_cost_multiplier"]
                        for field in ("us_commission","us_minimum_fee","slippage_us"): cfg[field] *= scale
                        save(run/"config.json",cfg)
                        bridge = run/"data_bridge.yaml"
                        bridge.write_bytes(Path(item["bridge"]).read_bytes())
                        os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                        save(run/"research_provenance.json",dict(protocol_sha256=sha(HERE/"protocol.json"),case=row,
                            source_owner_sha256=source_owners,input_hashes=item["input_hashes"],config_sha256=sha(run/"config.json"),
                            signal_sha256=sha(signal_file),bridge_sha256=sha(bridge),retrospective_accounting_calibration=True))
                        result = json.loads(run_backtest(str(run)))
                        save(run/"backtest_tool_receipt.json",result)
                        row.update(status=result.get("status"),bench_record=result.get("bench_record"),error=result.get("error"))
                        benches = [asdict(b) for b in get_store().get_bench_history(artifact_id)]
                        save(run/"bench_readback.json",benches)
                        row["bench_rows"] = len(benches)
                        if result.get("status") != "ok" or result.get("bench_record",{}).get("status") != "recorded" or len(benches) != 1:
                            raise RuntimeError("Native calibration did not complete with one actual bench: " + str(result))
                        call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes="Accounting-only source successor validation, no alpha promotion")
                    except Exception as error:
                        row.update(status="error",error=str(error))
                    finally:
                        if artifact_id:
                            call(SdmStatusTool(),action="disable",artifact_id=artifact_id,reason="Accounting calibration only; no alpha or production eligibility")
                        accounts.append(row)
                        save(out/"accounts.json",accounts)
                        print("DONE",key,row["status"],row.get("bench_record"),flush=True)
                    if row["status"] != "ok":
                        raise RuntimeError("Preserved incomplete calibration; stop before repeating the unresolved failure")
    assert all(sha(path) == digest for path,digest in source_owners.items())
    save(out/"completion.json",dict(attempts=len(accounts),actual_benches=sum(r.get("bench_rows",0) for r in accounts),
        source_drift=False,orders_submitted=0,services_changed=0,alpha_claimed=False))
    print("NATIVE_SUCCESSOR_CALIBRATION_COMPLETED",len(accounts),flush=True)


if __name__ == "__main__": main()
