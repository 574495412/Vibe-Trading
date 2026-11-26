"""Native Registry/factor_analysis; no independent account return engine."""
import importlib.util
from pathlib import Path
import sys
import json

import numpy as np
import pandas as pd
import yaml
from common import HERE, ROOT, PRIOR, read, save, sha
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry
from src.factors.horizon_research import forward_labels, market_states, decision_calendar
from src.tools.factor_analysis_tool import FactorAnalysisTool


def compose(scores, states):
    a=scores['core_low_volatility_63']; b=scores['core_risk_adjusted_momentum_252_21']
    ra=a.rank(axis=1,pct=True); rb=b.rank(axis=1,pct=True)
    w=states.map({'trend':.25,'range':.5,'risk':.75}).astype(float)
    return {'lowvol':a,'riskadj':b,'blend':(ra+rb)/2,'tilt':ra.mul(w,axis=0)+rb.mul(1-w,axis=0)}


def main():
    p=read(HERE/'protocol.json');old=read(PRIOR/'prepared.json')
    for key in ['input_hashes','bridge_hashes']:
        for file,digest in old[key].items():assert sha(file)==digest,file
    close=pd.read_csv(PRIOR/'inputs_v3/total_return.csv',index_col=0,parse_dates=True)
    states=market_states(close['2800.HK']).state
    cohort=close[p['cohorts']['expanded50']];reg=Registry()
    scores={name:reg.compute(name,{'close':cohort}) for name in p['factor_ids']}
    mask=cohort.notna()
    for f in scores.values():mask &= f.notna()
    scores={n:f.where(mask) for n,f in scores.items()}
    methods=compose(scores,states);events=read(PRIOR/'inputs_v3/events.json')
    runtime=HERE/'runtime/diagnostics';runtime.mkdir(parents=True,exist_ok=False)
    calendars={};fields={};receipts=[]
    for h in p['horizons']:
        decisions,executions=decision_calendar(close.index,p['evaluation_start'],h)
        calendars[str(h)]={'decisions':[str(d.date()) for d in decisions],'executions':[str(d.date()) for d in executions]}
        for name,frame in methods.items():fields[f'score_{h}_{name}']=frame.reindex(decisions)
        labels=forward_labels(cohort,h,events)
        for offset in (0,h//2):
            positions=close.index.get_indexer(decisions)+offset;sample=close.index[positions[positions+h<len(close)]]
            valid=labels.reindex(sample).notna()
            for f in methods.values():valid &= f.reindex(sample).notna()
            end=pd.Series(close.index,index=close.index).shift(-h).reindex(sample);cut=pd.Timestamp(p['split'])
            slices={'all':pd.Series(True,index=sample),'train':end.lt(cut),'replay':pd.Series(sample>=cut,index=sample),
                    '2026':pd.Series(sample>=pd.Timestamp('2026-01-01'),index=sample),
                    **{s:states.reindex(sample).eq(s).fillna(False) for s in ['trend','range','risk']}}
            for segment,take in slices.items():
                folder=runtime/str(h)/f'offset_{offset}'/segment;folder.mkdir(parents=True)
                labels_file=folder/'returns.csv';labels.reindex(sample).where(valid).loc[take].to_csv(labels_file)
                for name,frame in methods.items():
                    file=folder/f'{name}.csv';frame.reindex(sample).where(valid).loc[take].to_csv(file)
                    result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(labels_file),
                        output_dir=str(folder/'artifacts/factor'/name),n_groups=5))
                    receipts.append({'horizon':h,'offset':offset,'slice':segment,'factor':name,'result':result,
                        'factor_sha256':sha(file),'label_sha256':sha(labels_file)})
        save(runtime/'factor_receipts.json',receipts)
        print('DIAGNOSTICS',h,len(receipts),flush=True)
    inputs=HERE/'inputs';inputs.mkdir(exist_ok=False);sources=[]
    fields_names=list(fields)+[f'decision_{h}' for h in p['horizons']]
    for symbol in p['cohorts']['expanded50']+['2800.HK','9618.HK','3690.HK']:
        f=pd.read_csv(PRIOR/'inputs_v3'/f'{symbol}.csv',index_col=0,parse_dates=True)[['open','high','low','close','volume']]
        for name,score in fields.items():f[name]=score[symbol].reindex(f.index) if symbol in score else np.nan
        for h in p['horizons']:f[f'decision_{h}']=f.index.isin(pd.to_datetime(calendars[str(h)]['decisions'])).astype(int)
        file=inputs/f'{symbol}.csv';f.to_csv(file,index_label='date')
        sources.append({'symbol':symbol,'type':'csv','path':str(file),'columns':{s:s for s in fields_names}})
    bridge=inputs/'data_bridge.yaml';bridge.write_text(yaml.safe_dump({'sources':sources}))
    states.to_csv(inputs/'states.csv')
    halts=[{'symbol':'2007.HK','start':'2024-04-02','notice_date':'2024-04-02','last_trade_date':'2024-03-28',
        'source':read(HERE/'source_receipts.json')[0]['url'],'resume':'2025-01-21','resumption_notice_date':'2025-01-21',
        'resumption_source':read(HERE/'source_receipts.json')[1]['url']}]
    f=pd.read_csv(inputs/'2007.HK.csv',index_col=0,parse_dates=True)
    assert not ((f.index>=halts[0]['start'])&(f.index<halts[0]['resume'])).any()
    assert f.index[f.index>=halts[0]['resume']][0]==pd.Timestamp('2025-01-21')
    source_paths=[Path(__file__),ROOT/'agent/src/factors/horizon_research.py',ROOT/'agent/src/factors/registry.py',
        ROOT/'agent/src/tools/factor_analysis_tool.py',ROOT/'agent/src/factors/factor_analysis_core.py']
    source_paths += [Path(importlib.util.find_spec(reg.get(n).module_path).origin) for n in p['factor_ids']]
    save(HERE/'prepared.json',{'protocol_sha256':sha(HERE/'protocol.json'),'bridges':{'expanded50':str(bridge)},'calendars':calendars,
        'lots':old['lots'],'settlement_dates':old['settlement_dates'],'suspensions':halts,'factor_calls':len(receipts),
        'source_hashes':{str(f):sha(f) for f in source_paths},'input_hashes':{str(f):sha(f) for f in inputs.iterdir() if f.is_file()},
        'prior_inputs':old['input_hashes'],'prior_bridges':old['bridge_hashes']})
    save(HERE/'data_quality.json',{'frozen_history_inherited':str(PRIOR/'data_quality.json'),'new_synthetic_bars':0,
        'suspension_sessions':int(((close.index>=halts[0]['start'])&(close.index<halts[0]['resume'])).sum()),
        'resumption_observed':True,'quotes_unchanged':True,'current_lot_backcast_not_certified':True,
        'main_common_mask':'Two registered factors only; repair cases preserve old seven-factor coverage'})


if __name__=='__main__':main()
