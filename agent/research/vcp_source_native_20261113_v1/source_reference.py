"""Quarantined reviewed source leaves and synthetic clock witnesses only."""
import ast
from dataclasses import dataclass,field
import math
from pathlib import Path
import sys
from types import ModuleType,SimpleNamespace
import numpy as np
import pandas as pd


def reference_namespace(root):
    module=ModuleType('pinned_vcp_reference');sys.modules[module.__name__]=module
    ns=module.__dict__;ns.update(np=np,pd=pd,dataclass=dataclass,field=field,math=math)
    tree=ast.parse((root/'config.py').read_text())
    classes=[n for n in tree.body if isinstance(n,ast.ClassDef)]
    assert all(not any(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) for x in n.body) for n in classes)
    exec(compile(ast.Module(body=classes,type_ignores=[]),'pinned_config','exec'),ns)
    ns['CONFIG']=ns['Config']()
    for filename,names in [('screener/swings.py',{'Swing','detect_swings'}),
                           ('screener/vcp.py',{'VCPResult','_contraction_depths','_accumulation_signals','analyse_vcp'}),
                           ('screener/backtest.py',{'Trade','_prepare','_rank_triggered','run_backtest'})]:
        tree=ast.parse((root/filename).read_text())
        chosen=[n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names]
        assert {n.name for n in chosen}==names
        exec(compile(ast.Module(body=chosen,type_ignores=[]),filename,'exec'),ns)
    return ns


def clock_witness(ns,volume=1000.,market_close=101.,entry_low=100.):
    index=pd.bdate_range('2020-01-01',periods=268)
    frame=pd.DataFrame({'Open':100.,'High':102.,'Low':99.,'Close':100.,'Volume':100.},index=index)
    frame.loc[index[261],['Open','High','Low','Close','Volume']]=[105.,115.,entry_low,108.,volume]
    frame.loc[index[262]:,['Open','High','Low','Close']]=[108.,110.,105.,108.]
    benchmark=frame.copy();benchmark['Close']=100.;benchmark.loc[index[260]:,'Close']=101.
    benchmark.loc[index[261],'Close']=market_close
    def prepared(raw,bench):
        result=raw.copy()
        result['base_ok']=False;result.loc[index[260],'base_ok']=True
        result['ma_trail']=90.;result['avg_vol']=100.;result['ext']=0.;result['rs_score']=.1
        return result
    context=dict(ns)
    context.update(_fetch=lambda *args:benchmark.copy(),fetch_bulk=lambda *args:{'SYNTH':frame.copy()},
        _prepare=prepared,analyse_vcp=lambda *args:SimpleNamespace(is_vcp=True,pivot=110.,stop=90.,final_range_pct=.05,recent_vol_ratio=.5),
        _assemble=lambda *args:args[-1])
    # Bind reviewed run function to the controlled namespace;all I/O is stubbed.
    tree=ast.parse((Path(__file__).parent/'references/source/screener/backtest.py').read_text())
    chosen=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='run_backtest')
    exec(compile(ast.Module(body=[chosen],type_ignores=[]),'source_toy_run','exec'),context)
    trades=context['run_backtest'](['SYNTH'])
    return [dict(entry_date=str(t.entry_date.date()),entry=t.entry,stop=t.stop0,exit_reason=t.reason) for t in trades]
