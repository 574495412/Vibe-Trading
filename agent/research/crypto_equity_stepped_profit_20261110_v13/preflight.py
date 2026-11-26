"""Validate exact parent sources and new native mode before financial executions."""

import ast
import sys
from pathlib import Path

from common import HERE, ROOT, read, save, sha


def main():
    p=read(HERE/"protocol.json")
    for f,d in {**p["source_hashes"],**p["input_hashes"]}.items():
        assert sha(f)==d,f
    sys.path.insert(0,str(ROOT/"agent"))
    from backtest.engines.global_equity import GlobalEquityEngine
    from backtest.runner import _load_module_from_file, _validate_signal_engine_class
    checks=[]
    for market in p["windows"]:
        parent=next(r for r in p["parents"] if r["market"]==market and r["window"]=="full")
        run=Path(parent["run_dir"])
        source=run/"code/signal_engine.py"
        ast.parse(source.read_text())
        module=_load_module_from_file(source,"stepped_parent_"+market)
        _validate_signal_engine_class(module.SignalEngine)
        for method in p["methods"]:
            cfg=read(run/"config.json")
            cfg.update(equity_profit_guard=method=="on",equity_profit_guard_mode="stepped20_25_40" if method=="on" else "half_arm_gain")
            engine=GlobalEquityEngine(cfg,market=market.lower())
            assert engine.equity_profit_guard==(method=="on")
            assert callable(module.SignalEngine().select_rebalance_targets_at)
            checks.append({"market":market,"method":method,"source_sha256":sha(source),
                "native_mode":engine.equity_profit_guard_mode,"new_financial_executions":0})
    save(HERE/"preflight.json",{"checks":checks,"trades_executed":0})
    print("Validated4 native mode/source contracts;0trades")


if __name__=="__main__":
    main()
