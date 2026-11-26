"""Native factor diagnostics and causal dense-score bridge for frozen entry phases."""
import importlib.util
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,PRIOR,DATA,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from src.factors.registry import Registry
from src.factors.horizon_research import forward_labels,market_states,decision_calendar
from src.tools.factor_analysis_tool import FactorAnalysisTool


def compose(scores,states):
    a=scores['core_low_volatility_63'];b=scores['core_risk_adjusted_momentum_252_21']
    ra=a.rank(axis=1,pct=True);rb=b.rank(axis=1,pct=True)
    w=states.map({'trend':.25,'range':.5,'risk':.75}).astype(float)
    return {'lowvol':a,'riskadj':b,'blend':(ra+rb)/2,'tilt':ra.mul(w,axis=0)+rb.mul(1-w,axis=0)}


def main():
    p=read(HERE/'protocol.json');old=read(PRIOR/'prepared.json')
    for group in ['input_hashes','prior_inputs','prior_bridges']:
        for file,digest in old[group].items():assert sha(file)==digest,file
    close=pd.read_csv(DATA/'inputs_v3/total_return.csv',index_col=0,parse_dates=True)
    state=market_states(close['2800.HK']).state;cohort=close[p['cohorts']['expanded50']]
    reg=Registry();scores={name:reg.compute(name,{'close':cohort}) for name in p['factor_ids']}
    common=cohort.notna()
    for f in scores.values():common &= f.notna()
    methods=compose({n:f.where(common) for n,f in scores.items()},state)
    events=read(DATA/'inputs_v3/events.json');count=0;new=[]
    for event in events:
        if event['symbol']=='0003.HK' and event['date']=='2021-06-04' and event['kind']=='split':
            assert abs(event['ratio']-1.05)<1e-10;new.append(p['bonus_event']);count+=1
        else:new.append(event)
    assert count==1;events=new
    calendars={};decisions={}
    for window,period in p['windows'].items():
        index=close.index[close.index<=period['end']];calendars[window]={}
        for h in period['horizons']:
            calendars[window][str(h)]={}
            for offset in (0,h//2):
                first=int(index.searchsorted(pd.Timestamp(period['start'])))+offset
                d,x=decision_calendar(index,str(index[first].date()),h)
                calendars[window][str(h)][str(offset)]={'decisions':[str(t.date()) for t in d],'executions':[str(t.date()) for t in x]}
                decisions[f'decision_{window}_{h}_{offset}']=d
    runtime=HERE/'runtime/diagnostics';runtime.mkdir(parents=True,exist_ok=False);receipts=[]
    for h in p['horizons']:
        labels=forward_labels(cohort,h,events)
        for offset in (0,h//2):
            dates=pd.to_datetime(calendars['full'][str(h)][str(offset)]['decisions'])
            positions=close.index.get_indexer(dates);sample=close.index[positions[positions+h<len(close)]]
            valid=labels.reindex(sample).notna()
            for f in methods.values():valid &= f.reindex(sample).notna()
            ends=pd.Series(close.index,index=close.index).shift(-h).reindex(sample);cut=pd.Timestamp(p['split'])
            slices={'all':pd.Series(True,index=sample),'train':ends.lt(cut),'replay':pd.Series(sample>=cut,index=sample),
                '2026':pd.Series(sample>=pd.Timestamp('2026-01-01'),index=sample),
                **{s:state.reindex(sample).eq(s).fillna(False) for s in ['trend','range','risk']}}
            for segment,take in slices.items():
                folder=runtime/str(h)/f'offset_{offset}'/segment;folder.mkdir(parents=True)
                labelfile=folder/'returns.csv';labels.reindex(sample).where(valid).loc[take].to_csv(labelfile)
                for name,f in methods.items():
                    file=folder/f'{name}.csv';f.reindex(sample).where(valid).loc[take].to_csv(file)
                    result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(labelfile),
                        output_dir=str(folder/'artifacts/factor'/name),n_groups=5))
                    receipts.append({'horizon':h,'offset':offset,'slice':segment,'factor':name,'result':result,
                        'factor_sha256':sha(file),'label_sha256':sha(labelfile)})
        save(runtime/'factor_receipts.json',receipts);print('DIAGNOSTICS',h,len(receipts),flush=True)
    folder=HERE/'inputs';folder.mkdir(exist_ok=False);sources=[]
    fields=[f'score_{name}' for name in methods]+list(decisions)
    for symbol in p['cohorts']['expanded50']+['2800.HK','9618.HK','3690.HK']:
        f=pd.read_csv(DATA/'inputs_v3'/f'{symbol}.csv',index_col=0,parse_dates=True)[['open','high','low','close','volume']]
        for name,score in methods.items():f[f'score_{name}']=score[symbol].reindex(f.index) if symbol in score else np.nan
        for field,d in decisions.items():f[field]=f.index.isin(d).astype(int)
        file=folder/f'{symbol}.csv';f.to_csv(file,index_label='date')
        sources.append({'symbol':symbol,'type':'csv','path':str(file),'columns':{name:name for name in fields}})
    bridge=folder/'data_bridge.yaml';bridge.write_text(yaml.safe_dump({'sources':sources}))
    state.to_csv(folder/'states.csv');save(folder/'events.json',events)
    modules=[Path(importlib.util.find_spec(reg.get(n).module_path).origin) for n in p['factor_ids']]
    sources_paths=[Path(__file__),ROOT/'agent/src/factors/registry.py',ROOT/'agent/src/factors/horizon_research.py',
        ROOT/'agent/src/tools/factor_analysis_tool.py',ROOT/'agent/src/factors/factor_analysis_core.py']+modules
    save(HERE/'prepared.json',{'protocol_sha256':sha(HERE/'protocol.json'),'bridge':str(bridge),'calendars':calendars,
        'lots':old['lots'],'settlement_dates':old['settlement_dates'],'suspensions':old['suspensions'],'factor_calls':len(receipts),
        'source_hashes':{str(f):sha(f) for f in sources_paths},'input_hashes':{str(f):sha(f) for f in folder.iterdir() if f.is_file()},
        'prior_inputs':read(DATA/'prepared.json')['input_hashes'],'source_review_sha256':sha(HERE/'source_review.json')})


if __name__=='__main__':main()
