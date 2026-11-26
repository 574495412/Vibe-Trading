"""229 isolated native hypothesis/config/SignalEngine/backtest/bench scenarios."""
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys
import time

import yaml

from common import HERE, ROOT, PRIOR, read, save, sha


def main():
    out = HERE / "runtime/accounts_v2"; out.mkdir(parents=True,exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE)+","+str(PRIOR),VIBE_TRADING_DATA_CACHE="false",MPLCONFIGDIR=str(out / "matplotlib"))
    sys.path.insert(0,str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    p, prep = read(HERE / "protocol.json"), read(HERE / "prepared.json")
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    for paths in [prep["input_hashes"],prep["source_hashes"],prep["prior_inputs"],prep["prior_bridges"]]:
        for file,digest in paths.items(): assert sha(file)==digest,file
    events = read(PRIOR / "inputs_v3/events.json")
    prior_protocol = read(PRIOR / "protocol.json")
    prior_cases = {r["key"]:r for r in read(PRIOR / "results.json")["accounts"]}
    sources = [ROOT / f for f in ["agent/backtest/engines/base.py","agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py","agent/backtest/loaders/local_loader.py","agent/backtest/runner.py",
        "agent/src/core/runner.py","agent/src/tools/backtest_tool.py"]] + [Path(__file__),HERE / "signal_engine.py"]
    bindings = {str(f):sha(f) for f in sources}
    save(out / "manifest.json",{"protocol_sha256":sha(HERE / "protocol.json"),"prepared_sha256":sha(HERE / "prepared.json"),
                                "source_hashes":bindings,"store_path":str(get_store().db_path)})
    grid=[]
    for h in p["horizons"]:
        for policy in p["policies"]:
            for cost in p["costs"]:
                for claim in p["claim_cases"]:
                    for halt in p["halt_marks"]:grid.append(("primary","expanded50",h,policy,cost,claim,halt,None))
    for cost in p["costs"]:
        for claim in p["claim_cases"]:grid.append(("control","benchmark",21,"benchmark",cost,claim,"last",None))
    for key in p["repair_keys"]:
        r=prior_cases[key]
        grid.append(("repair",r["cohort"],r["horizon"],r["policy"],r["cost"],r["claim"],"last",key))
    assert len(grid)==229
    receipts,accounts,prices,links=[],[],{},[]

    def call(tool,**kwargs):
        response=json.loads(tool.execute(**kwargs));receipts.append({"tool":tool.name,"arguments":kwargs,"result":response})
        save(out / "tool_receipts.json",receipts)
        assert response["status"]=="ok",response
        return response

    template=(HERE / "signal_engine.py").read_text()
    for group,cohort,h,policy,cost,claim,halt,old_key in grid:
        began=time.monotonic();key=f"{group}_{cohort}_{h}_{policy}_{cost}_{claim}_halt_{halt}"
        row={"key":key,"market":"HK","cohort":cohort,"horizon":h,"policy":policy,"cost":cost,"claim":claim,"halt":halt,"group":group,"prior_key":old_key}
        print("START",key,flush=True)
        try:
            hid=call(CreateHypothesisTool(),title=key,status="testing",universe="HK fixed end-2019 cohort",
                thesis="Expand historical universe and replay fixed factor/horizon/regime hypotheses before considering deployment",
                signal_definition=(prior_protocol if group=="repair" else p)["rules"].get(policy,"ETF control, 80% initial budget, buy and hold"),data_sources=["local"],
                skills=["factor-research","strategy-dev-manager"],invalidation_notes="; ".join(p["limitations"]))["hypothesis"]["hypothesis_id"]
            row["hypothesis_id"]=hid
            run=Path(call(GenerateBacktestConfigTool(),hypothesis_id=hid,start_date="2020-12-31",end_date=p["end"])["run_dir"])
            row["run_dir"]=str(run)
            call(ScaffoldSignalEngineTool(),hypothesis_id=hid,run_dir=str(run))
            code=template
            for name,value in {"SCORE_FIELD":f"score_{h}_{policy}" if policy!="benchmark" else "score_21_lowvol",
                "DECISION_FIELD":f"decision_{h}","TOP_K":p["top_k"],"BUDGET":p["budget"],"BENCHMARK":policy=="benchmark"}.items():
                code=re.sub(rf"(?m)^{name} = .+$",f"{name} = {value!r}",code)
            ast.parse(code);signal=run / "code/signal_engine.py";signal.write_text(code)
            art=call(SdmRegisterTool(),artifact_type="strategy",name=key,universe="equity_hk",hypothesis_id=hid,
                signal_definition=(prior_protocol if group=="repair" else p)["rules"].get(policy,"ETF control"),entry_rules=f"Every {h} actual sessions, prior close then next open",
                exit_rules="Native rebalance, corporate actions, terminal liquidation",position_sizing="Top5 at 80%, HK cash, explicit backcast lot scenario",
                signal_engine_path=str(signal),developer="Local expanded HK research",model_version=HERE.name,artifact_version=sha(signal),
                intended_use="Historical research only",limitations="; ".join(p["limitations"]))["artifact"]
            row["artifact_id"]=art["id"]
            bridge=Path((read(PRIOR/"prepared.json") if group=="repair" else prep)["bridges"][cohort if cohort!="benchmark" else "expanded50"])
            bridge_rows=yaml.safe_load(bridge.read_text())["sources"]
            codes=[s["symbol"] for s in bridge_rows] if cohort!="benchmark" else ["2800.HK"]
            (run / "data_bridge.yaml").write_bytes(bridge.read_bytes());os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"]=str(run / "data_bridge.yaml")
            fee=p["costs"][cost]
            cfg={"codes":codes,"start_date":"2020-12-31","end_date":p["end"],"evaluation_start_date":p["evaluation_start"],
                "source":"local","interval":"1D","initial_cash":p["initial_cash_hkd"],"leverage":1,"position_adjustment":"rebalance",
                "rebalance_mask":prep["calendars"][str(h)]["executions"] if cohort!="benchmark" else [p["evaluation_start"]],
                "hk_cash_account":True,"hk_capacity_execution":"partial","hk_suspensions":prep["suspensions"],"hk_suspension_valuation":halt,"hk_require_explicit_lots":True,"hk_lot_sizes":{s:prep["lots"][s] for s in codes},
                "hk_all_in_fee_bps":fee["fee_bps"],"hk_minimum_fee":fee["minimum_fee"],"slippage_hk":fee["slippage_bps"]/10000,
                "equity_max_previous_volume_fraction":p["max_previous_volume_fraction"],"hk_unknown_cash_claim_value":claim,
                "hk_settlement_dates":prep["settlement_dates"],"hk_corporate_actions":[e for e in events if e["symbol"] in codes],
                "artifact_id":art["id"],"bench_type":"initial"}
            save(run / "config.json",cfg)
            save(run / "research_provenance.json",{"config_sha256":sha(run / "config.json"),"signal_sha256":sha(signal),
                "bridge_sha256":sha(run / "data_bridge.yaml"),"source_hashes":bindings,"protocol_sha256":sha(HERE / "protocol.json")})
            result=json.loads(run_backtest(str(run)));save(run / "backtest_tool_receipt.json",result)
            row.update(status=result["status"],bench=result.get("bench_record"),error=result.get("error"))
            if result["status"]=="ok":call(LinkAutopilotBacktestTool(),hypothesis_id=hid,run_dir=str(run),notes="Expanded historical HK research; not OOS or deployment approval")
            benches=[asdict(b) for b in get_store().get_bench_history(art["id"])];save(run / "bench_readback.json",benches);row["bench_rows"]=len(benches)
            for file in sorted((run / "artifacts").glob("ohlcv_*.csv")):
                digest=sha(file)
                if digest in prices:
                    temp=file.with_suffix('.dedup-tmp');os.link(prices[digest],temp);os.replace(temp,file);links.append(str(file))
                else:prices[digest]=file
        except Exception as exc:
            row.update(status="error",error=str(exc))
        row["seconds"]=round(time.monotonic()-began,3);accounts.append(row);save(out / "accounts.json",accounts)
        print("DONE",key,row["status"],row.get("bench"),flush=True)
    assert all(sha(f)==h for f,h in bindings.items())
    save(out / "completion.json",{"attempts":len(accounts),"native_success":sum(r['status']=='ok' for r in accounts),
        "deduplicated_ohlcv_files":len(links),"orders_submitted":0,"services_changed":0})


if __name__ == "__main__":main()
