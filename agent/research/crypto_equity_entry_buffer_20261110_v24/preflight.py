"""Validate generated native signal causality against actual frozen inputs."""
import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE,read,save,sha
p=read(HERE/'protocol.json')
for f,d in {**p['source_hashes'],**p['input_hashes'],**p['protected_hashes']}.items(): assert sha(f)==d,f
inputs={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in p['cases'][0]['bridge']['sources']}
path=HERE/'signals/combined.py';spec=importlib.util.spec_from_file_location('generated_combination',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
a=mod.SignalEngine();complete=a.generate(inputs);cut=pd.Timestamp('2024-07-01')
b=mod.SignalEngine();prefix=b.generate({s:f.loc[:cut] for s,f in inputs.items()})
changed={s:f.copy() for s,f in inputs.items()}
for f in changed.values():
    f.loc[f.index>cut,'riskadj_score']*=-7;f.loc[f.index>cut,'entry_adx14']=0
c=mod.SignalEngine();future=c.generate(changed)
for s in complete:
    pd.testing.assert_series_equal(complete[s].loc[:cut],prefix[s],check_exact=True)
    pd.testing.assert_series_equal(complete[s].loc[:cut],future[s].loc[:cut],check_exact=True)
    pd.testing.assert_series_equal(a._entry_quality[s].loc[:cut],b._entry_quality[s],check_exact=True)
    pd.testing.assert_series_equal(a._entry_quality[s].loc[:cut],c._entry_quality[s].loc[:cut],check_exact=True)
# Selector prefix equality includes actual historical funded holdings from parent native fills.
parent=next(r for r in p['corrected_parent_accounts'] if r['policy']=='off' and r['window']=='full' and r['cost']=='standard' and r['tax']==0)
held={};checks=0
fills=[]
import json
for line in (Path(parent['run_dir'])/'artifacts/fills.jsonl').read_text().splitlines(): fills.append(json.loads(line))
for day in p['cases'][0]['config']['rebalance_mask']:
    stamp=pd.Timestamp(day)
    if stamp>cut: continue
    held={}
    for f in fills:
        if f['timestamp'][:10]<day:held[f['symbol']]=held.get(f['symbol'],0)+f['signed_quantity']
    active={s for s,q in held.items() if q>1e-9}
    # Native execution uses previous completed close, not current-day strength.
    scores={s:series.shift(1).loc[stamp] for s,series in complete.items()}
    assert a.select_rebalance_targets_at(scores,active,stamp)==b.select_rebalance_targets_at(scores,active,stamp)==c.select_rebalance_targets_at(scores,active,stamp)
    checks+=1
save(HERE/'preflight.json',{'symbols':len(inputs),'signal_prefix_checks':len(inputs),'quality_prefix_checks':len(inputs),'observed_funded_holdings_selector_checks':checks,
    'historical_truncation_exact':True,'future_factor_and_adx_perturbation_exact_prefix':True,'source':str(path),'source_sha256':sha(path),'preflight_source_sha256':sha(HERE/'preflight.py'),'new_account_outcomes_seen':0})
print('PREFLIGHT',len(inputs),'symbols',checks,'actual-held historical decisions')
