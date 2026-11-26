"""Native54month asof history,exact12month inputs,Registry and actual FA."""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE,read,save,sha,panel
from backtest.loaders.sec_common_equity import index_common_equity_facts,common_equity_snapshot,common_equity_one_year_inputs
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings,ANNUAL_FORMS
from src.factors.registry import Registry
from screen_stage import finish


def metadata(source,facts_path):
    rows=[]
    for path in source['sources']:
        if path==facts_path:continue
        obj=read(path);columns=obj['filings']['recent']if'filings'in obj else obj
        keys=['form','accessionNumber','filingDate','reportDate','acceptanceDateTime'];n=len(columns.get('form',[]))
        if any(len(columns.get(k,[]))!=n for k in keys):raise ValueError('Unaligned original annual metadata')
        for i,form in enumerate(columns['form']):
            if form in ANNUAL_FORMS and columns['filingDate'][i]>='2019-01-01':rows.append({k:columns[k][i]for k in keys})
    return rows


def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()


def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'research_protocol.json');f=read(HERE/'implementation_freeze.json')
    for path,h in {**f['owner_hashes'],**f['input_hashes']}.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);dates,codes=baseline.index,baseline.columns
    assert baseline.shape==(42,495)and labels.index.equals(dates)and labels.columns.equals(codes)
    cal=xcals.get_calendar('XNYS',start=p['history']['start'],end=p['history']['end'])
    sessions=cal.sessions_in_range(p['history']['start'],p['history']['end'])
    history=pd.DatetimeIndex([v[-1]for _,v in pd.Series(sessions,index=sessions).groupby(sessions.to_period('M'))])
    assert len(history)==54 and dates.isin(history).all();clocks={str(d.date()):cal.session_close(d).isoformat()for d in history}
    equity=pd.DataFrame(np.nan,index=history,columns=codes);members=read(p['inputs']['issuer_plan'])['issuer_members']
    out=HERE/'runtime/analysis';(out/'issuers').mkdir(parents=True)
    methods=Counter();reasons=Counter();states_count=stock_states=future_rows=future_issuers=prefixes=0
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        symbols=[n+'.US'for n in names if n+'.US'in codes]
        if not symbols:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'));facts_path=next(s for s in source['sources']if s.endswith('/companyfacts.json'))
        index=index_common_equity_facts(read(facts_path));filings=index_annual_operating_filings(metadata(source,facts_path));proofs={};states=[]
        for day in history:
            label=str(day.date());value=common_equity_snapshot(filings,index,asof=clocks[label]);key=digest(value);proofs[key]=value
            states_count+=1;reasons[value['reason']]+=1
            if value['status']=='KNOWN_COMMON_EQUITY':methods[value['method']]+=1
            for symbol in symbols:
                stock_states+=1
                if value['value']is not None:equity.at[day,symbol]=float(value['value'])
                states.append(dict(symbol=symbol,decision=label,asof=clocks[label],proof_sha256=key))
        cutoff='2024-12-31';asof=clocks[cutoff];original=common_equity_snapshot(filings,index,asof=asof)
        later=sum(isinstance(r.get('filed'),str)and r['filed']>cutoff for rows in index.values()for r in rows)
        future_rows+=later;future_issuers+=later>0
        changed={k:[dict(r,val=10**30)if isinstance(r.get('filed'),str)and r['filed']>cutoff else r for r in rows]for k,rows in index.items()}
        past={k:[r for r in rows if not(isinstance(r.get('filed'),str)and r['filed']>cutoff)]for k,rows in index.items()}
        known_filings=[r for r in filings if pd.Timestamp(r['available_at'])<=pd.Timestamp(asof)]
        assert common_equity_snapshot(filings,changed,asof=asof)==original
        assert common_equity_snapshot(known_filings,past,asof=asof)==original;prefixes+=1
        save(out/'issuers'/(cik+'.json'),dict(states=states,proofs=proofs,actual_future_rows=later))
        if number%100==0:print('NATIVE_CHEQ_HISTORY',number,flush=True)
    equity.to_csv(out/'equity_history.csv')
    pd.testing.assert_frame_equal(equity.loc[dates],panel(p['inputs']['prior_common_panel']),check_exact=True)
    mapping=common_equity_one_year_inputs(equity,dates)
    for key,value in mapping.items():value.to_csv(out/(key.removeprefix('fund:')+'.csv'))
    registry=Registry();raw=registry.compute(p['factor_id'],mapping).where(baseline.notna());raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv')
    save(HERE/'registry_metadata.json',registry.get(p['factor_id']).meta);checks=[]
    for end in [dates[10],dates[21],dates[34]]:
        changed=equity.copy();changed.loc[changed.index>end]*=17
        a=common_equity_one_year_inputs(changed,dates[dates<=end]);b=common_equity_one_year_inputs(equity.loc[:end],dates[dates<=end])
        for key in a:pd.testing.assert_frame_equal(a[key],b[key],check_exact=True)
        future={k:v.copy()for k,v in mapping.items()}
        future['fund:conditional_common_equity'].loc[dates>end]*=17
        future['fund:conditional_common_equity_lag12m'].loc[dates>end]*=3
        left=registry.compute(p['factor_id'],future).where(baseline.notna()).loc[:end]
        right=registry.compute(p['factor_id'],b).where(baseline.loc[:end].notna())
        pd.testing.assert_frame_equal(raw.loc[:end],left,check_exact=True);pd.testing.assert_frame_equal(left,right,check_exact=True)
        checks.append(dict(cutoff=str(end.date()),actual_future_input_values_perturbed=True,history_and_Registry_prefix_exact=True))
    save(HERE/'input_verification.json',dict(historical_issuer_months=states_count,stock_month_states=stock_states,history_months=54,
        history_clocks=clocks,common_reasons=dict(reasons),common_methods=dict(methods),known_history_cells=int(equity.notna().sum().sum()),
        finite_scores=int(raw.notna().sum().sum()),known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},
        raw_future_prefix_issuers=prefixes,issuers_with_actual_future_rows=future_issuers,actual_future_fact_rows=future_rows,
        Registry_prefix_checks=checks,prior42month_common_values_exact=True,metadata_error_issuers=0,new_market_financial_dividend_action_requests=0))
    finish(p,mapping,raw,labels,dates,codes,registry,out)
    for path,h in {**f['owner_hashes'],**f['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete_native_history_Registry_FA',new_accounts=0,new_benches=0))


if __name__=='__main__':main()
