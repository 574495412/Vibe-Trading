"""Unchanged full candidate, native diagnostics and subsequent-period accounts."""
from copy import deepcopy
import argparse
from pathlib import Path
import importlib.util
import json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,STUDIES,PRIOR,read,save,sha
from cached_filings import prepare as prepare_filings


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',default='input_manifest.json');parser.add_argument('--output',default='inputs_account');args=parser.parse_args()
    protocol=read(HERE/'protocol.json');inputs=read(HERE/args.manifest)
    out=HERE/'runtime'/args.output;out.mkdir(exist_ok=False)
    members=read(STUDIES/'us_pre2021_universe_inputs_20261111_v1/members.json')['rows']
    cal=xcals.get_calendar('XNYS');schedule=cal.schedule.loc['2020-01-02':'2026-10-30']
    close=pd.read_csv(inputs['reference_path'],index_col=0,parse_dates=True).reindex(schedule.index[schedule.index<='2026-09-30'])
    assert len(close.columns)==505
    decisions=pd.DatetimeIndex([d for d in cal.sessions_in_range('2022-12-30','2026-08-31') if cal.next_session(d).month!=d.month])
    assert len(decisions)==45
    ends=list(decisions[1:])+[pd.Timestamp('2026-09-30')]
    quotes={r['symbol']:pd.read_csv(r['path'],index_col=0,parse_dates=True) for r in yaml.safe_load(Path(inputs['bridge']).read_text())['sources']}
    cfg=read(PRIOR/'runtime/inputs_price_return_split/base_config.json')
    late=read(inputs['late_base_config'])
    remap={'ELV':'ANTM','BALL':'BLL','META':'FB','GEN':'NLOK','WTW':'WLTW','CTRA':'COG','BBWI':'LB','FBIN':'FBHS','PARA':'VIAC'}
    reasons={'EARLY_CASH_DISTRIBUTION_AMOUNT_OR_PAYMENT_SOURCE_UNRESOLVED','EARLY_CASH_UNIT_COMPLEX_ADJUSTMENT_REQUIRES_PRIMARY_CONFIRMATION'}
    actions=[];excluded=[]
    for original in late['us_corporate_actions']:
        event=deepcopy(original);s=event['symbol'].removesuffix('.US');event['symbol']=remap.get(s,s)+'.US'
        is_cash=event['kind']=='dividend' or (event['kind']=='unsupported' and event.get('terminal') is False and event.get('reason') in reasons)
        (excluded if is_cash else actions).append(event)
    # Preserve prior known early termination: old members are not silently replaced.
    early_book=read(STUDIES/'us_pre2021_terminal_events_20261111_v1/event_book.json')['events']
    terminal={e['symbol']+'.US':e['first_missing_session'] for e in early_book if e['symbol'] not in ['LB','COG','FBHS']}
    for event in actions:
        if event['kind']=='merger' or (event['kind']=='unsupported' and event.get('terminal') is True):
            symbol=event['symbol'];terminal[symbol]=min(terminal.get(symbol,event['date']),event['date'])
    active=pd.DataFrame(True,index=close.index,columns=close.columns)
    for symbol,date in terminal.items():
        if symbol in active:active.loc[active.index>=date,symbol]=False
    valid=close.notna().rolling(253,min_periods=253).sum().eq(253)&active
    observed=pd.DataFrame({s:f.close.reindex(decisions) for s,f in quotes.items()}).reindex(columns=close.columns)
    eligible=valid.reindex(decisions)&observed.notna()&observed.gt(0)
    life_path=STUDIES/'quarterly_earnings_inputs_20261105_v1/features.json';life=read(life_path)
    identity={m['symbol']+'.US':m['raw_source_cik'] for m in members};identity.update({'APA.US':'0001841666','TSLA.US':'0001318605'})
    lifecycle_exclusions=[]
    for date in decisions:
        for symbol,cik in identity.items():
            state=life.get(str(date.date()),{}).get(cik,{}).get('source_state',{})
            if state.get('lifecycle_exclusion'):
                eligible.at[date,symbol]=False
                lifecycle_exclusions.append(dict(symbol=symbol,date=str(date.date()),source_state=state))
    manifest,filing_sources=prepare_filings(schedule,decisions,members,out/'cached_filing_inputs.json')
    legacy=STUDIES/'early_corporate_actions_native_20261111_v1/legacy_filing_inputs.py'
    spec=importlib.util.spec_from_file_location('later_fixed_legacy',legacy);helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    spy_path=STUDIES/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv'
    spy=pd.read_csv(spy_path,index_col=0,parse_dates=True).total_return
    registry=Registry()
    m=registry.compute('core_momentum_252_21',dict(close=close,cash_dividend=close*0,split_ratio=close*0+1)).reindex(decisions).where(eligible)
    a=registry.compute('core_momentum_acceleration_231_21',dict(close=close)).reindex(decisions).where(eligible)
    f=registry.compute('core_filing_response_excess_return',helper.window_panels(close,spy,m,manifest)).where(eligible)
    ranks={k:v.rank(axis=1,pct=True) for k,v in dict(momentum=m,acceleration=a,filing=f).items()}
    price=(2*ranks['momentum']+ranks['acceleration'])/3
    combined=combine_factors(dict(price=price,filing=ranks['filing']),method='equal',standardize=False).composite
    pd.testing.assert_frame_equal(combined,((price+ranks['filing'])/2).where(ranks['filing'].notna(),price),check_names=False)
    scores=dict(momentum=ranks['momentum'],acceleration=price,combined=combined)
    components=dict(raw_momentum=m,raw_acceleration=a,raw_filing=f)
    labels=pd.DataFrame(np.nan,index=decisions,columns=close.columns);censors=[]
    for date,end in zip(decisions,ends,strict=True):
        complete=close.loc[date:end].notna().all()&active.loc[date]
        labels.loc[date]=(close.loc[end]/close.loc[date]-1).where(complete)
        for symbol,boundary in terminal.items():
            if symbol in labels and date<pd.Timestamp(boundary)<=end:
                labels.at[date,symbol]=np.nan;censors.append(dict(symbol=symbol,decision=str(date.date()),date=boundary))
    receipts=[]
    for name,frame in {**scores,**components}.items():frame.to_csv(out/(name+'.csv'))
    mature=pd.Series(ends,index=decisions)
    selections={'all':pd.Series(True,index=decisions),**{str(y):mature.dt.year.eq(y) for y in [2023,2024,2025,2026]}}
    for split,chosen in selections.items():
        folder=out/'diagnostics'/split;folder.mkdir(parents=True)
        returns=folder/'returns.csv';labels.loc[chosen].to_csv(returns)
        for name,frame in {**scores,**components}.items():
            path=folder/(name+'.csv');frame.loc[chosen].where(labels.loc[chosen].notna()).to_csv(path)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(returns),output_dir=str(folder/'artifacts'/name),n_groups=5))
            assert result['status']=='ok',result
            receipts.append(dict(factor=name,split=split,result=result,factor_csv=str(path),return_csv=str(returns)))
            save(out/'factor_receipts.json',receipts)
    entries=[];fields=['score_monthly_'+p for p in protocol['markets']['US']['policies']]+['decision_monthly']
    for symbol,frame in quotes.items():
        q=frame.copy()
        for policy in protocol['markets']['US']['policies']:
            q['score_monthly_'+policy]=(1. if symbol=='SPY.US' else np.nan) if policy=='benchmark' else scores[policy][symbol].reindex(q.index) if symbol in scores[policy] else np.nan
        q['decision_monthly']=q.index.isin(decisions).astype(int)
        path=out/(symbol+'.csv');q.to_csv(path,index_label='date')
        entries.append(dict(symbol=symbol,type='csv',path=str(path),columns={k:k for k in fields}))
    cfg.update(start_date='2022-12-30',evaluation_start_date='2023-01-03',end_date='2026-09-30',codes=[r['symbol'] for r in entries],
        us_corporate_actions=actions,us_settlement_dates=[str(d.date()) for d in cal.sessions_in_range('2022-12-30','2026-11-30')],
        rebalance_mask=[str(cal.next_session(d).date()) for d in decisions],research_account_return_basis='net_price_return_excluding_all_cash_dividends')
    cfg.pop('artifact_id',None);cfg.pop('bench_type',None)
    save(out/'base_config.json',cfg);save(out/'protocol.json',protocol)
    bridge=out/'bridge.yaml';bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    hashes={**inputs['source_hashes'],**filing_sources,str(life_path):sha(life_path),str(legacy):sha(legacy),str(spy_path):sha(spy_path),str(HERE/args.manifest):sha(HERE/args.manifest)}
    info=dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        input_hashes={r['path']:sha(r['path']) for r in entries},calendars=dict(monthly=dict(decisions=[str(d.date()) for d in decisions],executions=[str(cal.next_session(d).date()) for d in decisions])))
    save(out/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=hashes,markets=dict(US=info)))
    save(out/'excluded_cash_events.json',dict(events=excluded,all_policies_andSPY_same_exclusion=True))
    save(out/'screen_summary.json',dict(factor_analysis_calls=len(receipts),results=receipts,original_selection_members=505,
        decisions=45,eligible_min=int(eligible.sum(axis=1).min()),eligible_max=int(eligible.sum(axis=1).max()),
        label_censors=censors,missing_label_cells=int(labels.isna().sum().sum()),lifecycle_exclusions=lifecycle_exclusions,
        filing_windows=sum(len(v) for v in manifest.values()),cash_events_excluded=len(excluded),retained_actions=len(actions),
        network_requests=0,actual_native_accounts=0,production_eligible=False))
    print('LATER_NATIVE_PREPARED',len(receipts),'native factor diagnostics;',len(entries),'quote frames;8 accounts;45months;network0')


if __name__=='__main__':main()
