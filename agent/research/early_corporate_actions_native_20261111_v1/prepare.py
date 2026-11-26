"""Prepare fixed early-history factors and quotes; all account math stays native."""
from pathlib import Path
import sys
import json
import importlib.util
import pandas as pd
import numpy as np
import exchange_calendars as xcals
import yaml
from common import HERE, ROOT, read, save, sha

def main():
    out = HERE / 'runtime/inputs_v1'
    out.mkdir(parents=True,exist_ok=False)
    protocol = read(HERE/'protocol.json')
    save(out/'protocol.json',protocol)
    catalog = read(HERE/'catalog.json')
    for p,d in catalog['source_hashes'].items():
        assert sha(p)==d,p
    sys.path.insert(0,str(ROOT/'agent'))
    from src.factors.registry import Registry
    from src.quantlib.combination import combine_factors
    from src.tools.factor_analysis_tool import FactorAnalysisTool
    old = HERE.parent/'topk_dropout_native_20261106_v1'
    sys.path.insert(0,str(old))
    spec=importlib.util.spec_from_file_location('early_legacy_filing',HERE/'legacy_filing_inputs.py')
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    close_path=HERE.parent/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv'
    close=pd.read_csv(close_path,index_col=0,parse_dates=True)
    cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2026-11-01')
    decisions=pd.DatetimeIndex([d for d in cal.sessions_in_range('2020-12-31','2022-11-30') if cal.next_session(d).month!=d.month])
    assert len(decisions)==24
    nominal_path=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    nominal=pd.read_parquet(nominal_path)
    nominal['date']=pd.to_datetime(nominal.date)
    raw_path=HERE.parent/'broad_price_units_20261105_v1/release_subset.parquet'
    raw=pd.read_parquet(raw_path)
    raw=raw.set_index(['ticker','date'])
    quotes={}
    for s in close:
        g=nominal.loc[nominal.historical_symbol.eq(s[:-3])].set_index('date').sort_index()
        assert g.index.is_unique and g.error.isna().all()
        frame=g[['nominal_candidate_'+k for k in ['open','high','low','close']]].astype(float)
        frame.columns=['open','high','low','close']
        values=raw.loc[g.package_label.iloc[0]].reindex(frame.index)
        factor=g.unit_factor_numerator.astype(float)/g.unit_factor_denominator.astype(float)
        frame['volume']=values.volume.where(~values.source.eq('yahoo'),values.volume/factor)
        quotes[s]=frame
    valid=close.notna().rolling(253,min_periods=253).sum().eq(253)
    nominal_close=pd.DataFrame({s:f.close.reindex(close.index) for s,f in quotes.items()})
    eligible=valid & np.isfinite(nominal_close) & nominal_close.gt(0)
    reference=Registry().compute('core_momentum_252_21',{'close':close,'cash_dividend':close*0,'split_ratio':close*0+1}).reindex(decisions).where(eligible.reindex(decisions))
    manifest, event_hashes=helper.event_manifest(HERE.parent,reference,sha,save,out/'event_manifest.json',connect_successors=True)
    # Frozen ETF price/distribution source has early history; no fresh price
    # patch, forward fill, fabricated payment or rescaled daily minute source.
    etf_path=HERE.parent/'factor_etf_combinations_20261105_v1/data.json'
    etf=read(etf_path)
    spy=pd.DataFrame.from_dict(etf['prices']['SPY'],orient='index').astype(float)
    spy.index=pd.to_datetime(spy.index);spy=spy.sort_index()
    prior_meta=read(old/'runtime/acceleration_filing_v1/candidate_inputs.json')['acceleration_filing']
    spy_feature_path=next(p for p in prior_meta['extra_input_hashes'] if p.endswith('/inputs/SPY.US.csv'))
    spy_feature=pd.read_csv(spy_feature_path,index_col=0,parse_dates=True).total_return
    assert spy_feature.index.min()<=pd.Timestamp('2020-01-02')
    registry=Registry()
    def build(prices,market):
        momentum=registry.compute('core_momentum_252_21',{'close':prices,'cash_dividend':prices*0,'split_ratio':prices*0+1}).reindex_like(reference).where(reference.notna())
        acceleration=registry.compute('core_momentum_acceleration_231_21',{'close':prices}).reindex_like(reference).where(reference.notna())
        filing=registry.compute('core_filing_response_excess_return',helper.window_panels(prices,market,reference,manifest))
        ranks={k:v.rank(axis=1,pct=True) for k,v in {'momentum':momentum,'a':acceleration,'f':filing}.items()}
        price=(2*ranks['momentum']+ranks['a'])/3
        combo=combine_factors({'price':price,'filing':ranks['f']},method='equal',standardize=False).composite
        return {'momentum':ranks['momentum'],'acceleration':price,'combined':combo},{'raw_momentum':momentum,'raw_acceleration':acceleration,'raw_filing':filing}
    scores,components=build(close,spy_feature)
    changed=close.copy();changed.loc['2022-01-01':]*=3
    changed_spy=spy_feature.copy();changed_spy.loc['2022-01-01':]*=2
    altered,_=build(changed,changed_spy)
    for name in scores:pd.testing.assert_frame_equal(scores[name].loc[:'2021-12-31'],altered[name].loc[:'2021-12-31'])
    executions=[str(cal.next_session(d).date()) for d in decisions]
    cfg=read(HERE.parent/'acceleration_filing_revalidation_20261111_v1/runtime/inputs_v1/US/base_config.json')
    cfg.update(start_date='2020-12-31',evaluation_start_date='2021-01-04',end_date='2022-12-30',codes=sorted(list(close)+['SPY.US']),rebalance_mask=executions,us_settlement_dates=[str(d.date()) for d in cal.sessions_in_range('2020-12-31','2023-02-01')],us_corporate_actions=catalog['native_events'])
    for ex,e in etf['dividends']['SPY'].items():
        if '2020-12-31'<=ex<='2022-12-30':
            cfg['us_corporate_actions'].append({'symbol':'SPY.US','date':ex,'kind':'dividend','amount':float(e['amount']),'pay_date':e['pay_date'],'source':str(etf_path)})
    # Labels remain a monthly predictive diagnostic; material unknown action
    # intervals are censored rather than treated as realized portfolio returns.
    labels=pd.DataFrame(np.nan,index=decisions,columns=close.columns)
    ends=list(decisions[1:])+[pd.Timestamp('2022-12-30')]
    for d,end in zip(decisions,ends,strict=True):
        labels.loc[d]=close.loc[end]/close.loc[d]-1
        for e in catalog['native_events']:
            if e['kind']=='unsupported' and d<pd.Timestamp(e['date'])<=end:
                labels.at[d,e['symbol']]=np.nan
    folder=out/'US';folder.mkdir()
    receipts=[]
    maturity=pd.Series(ends,index=decisions)
    splits={'all':pd.Series(True,index=decisions),'train':maturity.lt('2022-01-01'),'replay':pd.Series(decisions>='2022-01-01',index=decisions)}
    for split,chosen in splits.items():
        target=folder/'diagnostics'/split;target.mkdir(parents=True)
        returns=target/'returns.csv';labels.loc[chosen].to_csv(returns)
        for name,f in {**scores,**components}.items():
            path=target/(name+'.csv');f.where(labels.notna()).loc[chosen].to_csv(path)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(returns),output_dir=str(target/'artifacts'/name),n_groups=5))
            receipts.append({'factor':name,'split':split,'result':result,'factor_csv':str(path),'return_csv':str(returns)})
    quotes['SPY.US']=spy
    entries=[];fields=['score_monthly_'+p for p in protocol['markets']['US']['policies']]+['decision_monthly']
    for s,frame in quotes.items():
        f=frame.loc['2020-12-31':'2022-12-30'].copy()
        for p in protocol['markets']['US']['policies']:
            f['score_monthly_'+p]=(1. if s=='SPY.US' else np.nan) if p=='benchmark' else scores[p][s].reindex(f.index) if s in scores[p] else np.nan
        f['decision_monthly']=f.index.isin(decisions).astype(int)
        path=folder/'inputs'/(s+'.csv');path.parent.mkdir(exist_ok=True);f.to_csv(path,index_label='date')
        entries.append({'symbol':s,'type':'csv','path':str(path),'columns':{n:n for n in fields}})
    save(folder/'base_config.json',cfg)
    bridge=folder/'data_bridge.yaml';bridge.write_text(yaml.safe_dump({'sources':entries}))
    info={'bridge':str(bridge),'bridge_sha256':sha(bridge),'base_config':str(folder/'base_config.json'),'base_config_sha256':sha(folder/'base_config.json'),'input_hashes':{r['path']:sha(r['path']) for r in entries},'calendars':{'monthly':{'decisions':[str(d.date()) for d in decisions],'executions':executions}}}
    owners=[Path(__file__),HERE/'legacy_filing_inputs.py',HERE/'catalog.py',HERE/'catalog.json',HERE/'protocol.json',HERE/'signal_engine.py',close_path,etf_path,Path(spy_feature_path),ROOT/'agent/src/factors/registry.py',ROOT/'agent/src/tools/factor_analysis_tool.py',ROOT/'agent/src/quantlib/combination.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes={**catalog['source_hashes'],**event_hashes,**{str(p):sha(p) for p in owners}}
    save(out/'prepared.json',{'protocol_sha256':sha(HERE/'protocol.json'),'source_and_input_hashes':hashes,'markets':{'US':info}})
    save(out/'factor_receipts.json',receipts)
    save(HERE/'screen_summary.json',{'calls':len(receipts),'results':receipts,'prefix_causality':True,'decision_count':len(decisions),'event_cells':sum(len(v) for v in manifest.values()),'eligible_min':int(reference.notna().sum(axis=1).min()),'eligible_max':int(reference.notna().sum(axis=1).max()),'material_unknown_label_cells_censored':int(labels.isna().sum().sum()),'independent_oos':False,'source_vintage_certified':False})
    print('EARLY_PREPARED',len(entries),'sources',len(decisions),'decisions',len(receipts),'factor analyses',flush=True)

if __name__=='__main__':main()
