"""Exercise exact HK sources and native hooks with zero financial execution."""

from pathlib import Path
import os
import sys

import pandas as pd
import yaml

from common import HERE,ROOT,read,save,sha
from build_signal import build_signal


def main():
    p=read(HERE/"protocol.json")
    prepared=read(HERE/"runtime/inputs_v1/prepared.json")
    for f,d in {**p["source_hashes"],**prepared["input_hashes"]}.items():
        assert sha(f)==d,f
    out=HERE/"runtime/preflight_v1"
    out.mkdir(parents=True,exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_DATA_CACHE="false")
    sys.path.insert(0,str(ROOT/"agent"))
    from backtest.loaders.local_loader import DataLoader
    from backtest.engines.global_equity import GlobalEquityEngine
    from backtest.runner import _load_module_from_file,_validate_signal_engine_class
    checks=[]
    for window,period in p["windows"]["HK"].items():
        parent=next(r for r in p["parents"] if r["window"]==window)
        run=Path(parent["run_dir"])
        cfg=read(run/"config.json")
        bridge=yaml.safe_load((run/"data_bridge.yaml").read_text())
        for source in bridge["sources"]:
            source["path"]=prepared["path_map"][source["path"]]
        path=out/(window+".yaml")
        path.write_text(yaml.safe_dump(bridge))
        frames=DataLoader(config_path=path).fetch(cfg["codes"],cfg["start_date"],cfg["end_date"],interval="1D")
        for method in p["methods"]:
            source=out/(window+"_"+method+".py")
            source.write_text(build_signal((run/"code/signal_engine.py").read_text(),method,p["budget"]))
            module=_load_module_from_file(source,"buffer_preflight_"+window+method)
            _validate_signal_engine_class(module.SignalEngine)
            signal=module.SignalEngine()
            generated=signal.generate(frames)
            ts=pd.Timestamp(period["start"])
            values={s:float(v.shift(1).loc[ts]) for s,v in generated.items()}
            targets=signal.select_rebalance_targets_at(values,frozenset(),ts)
            assert all(w==.8/3 for w in targets.values()) and sum(targets.values())<=.8+1e-9
            candidate={**cfg,"entry_feasibility":method in {"feasible","combined"},"entry_feasibility_slot_weight":.8/3}
            engine=GlobalEquityEngine(candidate,market="hk")
            assert engine.entry_feasibility==(method in {"feasible","combined"})
            checks.append({"window":window,"method":method,"source_sha256":sha(source),"native_loader_and_class_validated":True,"financial_executions":0})
    save(HERE/"preflight.json",{"checks":checks,"trades":0})
    print("Validated8 exact source/native hook contracts;0trades")


if __name__=="__main__":
    main()
