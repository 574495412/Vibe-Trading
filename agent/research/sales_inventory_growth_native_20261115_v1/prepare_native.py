"""Native historical annual snapshots,exactcalendar lags,Registry and FA."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,shutil
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.annual_sales_inventory import index_annual_operating_filings,index_annual_sales_inventory_facts as index_annual_operating_facts,annual_sales_inventory_snapshot as annual_operating_snapshot,annual_sales_inventory_calendar_lags as annual_operating_calendar_lags
from backtest.loaders.annual_operating_inputs import ANNUAL_FORMS
from src.factors.registry import Registry
from screen_stage import finish

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()

def metadata(source,facts_path):
    rows=[]
    for path in source['sources']:
        if path==facts_path:continue
        obj=read(path);columns=obj['filings']['recent']if'filings'in obj else obj
        n=len(columns.get('form',[]));keys=['form','accessionNumber','filingDate','reportDate','acceptanceDateTime']
        if any(len(columns.get(k,[]))!=n for k in keys):raise ValueError('Unaligned cached original submission arrays')
        for i,form in enumerate(columns['form']):
            if form in ANNUAL_FORMS and columns['filingDate'][i]>='2019-01-01':rows.append({k:columns[k][i]for k in keys})
    return rows

def main():
    assert not(HERE/'runtime').exists()
    p=read(HERE/'research_protocol.json');deps=read(HERE/'input_dependencies.json');frozen=read(HERE/'implementation_freeze.json')
    for group in ['owner_hashes','input_hashes']:
        for path,h in frozen[group].items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);labels=panel(p['inputs']['labels']);dates,codes=baseline.index,baseline.columns
    assert baseline.shape==(42,495)and dates.equals(labels.index)and codes.equals(labels.columns)
    cal=xcals.get_calendar('XNYS');sessions=cal.sessions_in_range('2021-03-01','2026-08-31')
    history=pd.DatetimeIndex([g[-1]for _,g in pd.Series(sessions,index=sessions).groupby(sessions.to_period('M'))])
    assert len(history)==66 and dates.isin(history).all()
    clocks={str(d.date()):cal.session_close(d).isoformat()for d in history}
    members=read(p['inputs']['issuer_plan'])['issuer_members'];out=HERE/'runtime/analysis';(out/'snapshots').mkdir(parents=True)
    fields={name:baseline*np.nan for name in ['annual_sales','annual_sales_lag12m','annual_sales_lag24m','annual_inventory','annual_inventory_lag12m','annual_inventory_lag24m']}
    reasons=Counter();methods=Counter();source_counts=Counter();snapshots=stock_months=future_cases=future_rows=future_issuers=metadata_errors=0
    archived_comparisons=[]
    for number,(cik,names)in enumerate(sorted(members.items()),1):
        symbols=[name+'.US'for name in names if name+'.US'in codes]
        if not symbols:continue
        source=read(Path(p['inputs']['financial_source_root'])/(cik+'.json'))
        facts_path=next(path for path in source['sources']if path.endswith('/companyfacts.json'));facts=read(facts_path);index=index_annual_operating_facts(facts)
        error=None
        try:filings=index_annual_operating_filings(metadata(source,facts_path))
        except ValueError as exc:filings=[];metadata_errors+=1;error=str(exc)
        proof={};states=[];hframe=pd.DataFrame(index=history,columns=['sales','inventory'],dtype=float)
        for day in history:
            label=str(day.date());value=annual_operating_snapshot(filings,index,asof=clocks[label]);h=digest(value);proof[h]=value;reasons[value['reason']]+=1;snapshots+=1
            for field in ['sales','inventory']:
                if value[field]is not None:hframe.at[day,field]=float(value[field]);source_counts['known_'+field]+=1
            states.append(dict(decision=label,asof=clocks[label],proof_sha256=h))
            previous=source['states'].get(label,{})
            if previous.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'and value.get('accession'):
                assert value['accession']==previous['accession'],(cik,label,value['accession'],previous['accession'])
                archived_comparisons.append([cik,label,value['accession']])
        lagged=annual_operating_calendar_lags(hframe,dates)
        for field in fields:
            raw_name=field.removeprefix('annual_')
            for symbol in symbols:fields[field][symbol]=lagged[raw_name];stock_months+=len(dates)if field=='annual_sales'else 0
        cutoff=str(dates[21].date());original=annual_operating_snapshot(filings,index,asof=clocks[cutoff])
        later=sum(r.get('filed','9999')>cutoff for rows in index.values()for r in rows);future_rows+=later;future_issuers+=later>0
        truncated={k:[r for r in rows if r.get('filed','9999')<=cutoff]for k,rows in index.items()}
        changed={k:[dict(r,val=999999999999999)if r.get('filed','9999')>cutoff else r for r in rows]for k,rows in index.items()}
        fm=[r for r in filings if pd.Timestamp(r['available_at'])<=pd.Timestamp(clocks[cutoff])]
        assert annual_operating_snapshot(fm,truncated,asof=clocks[cutoff])==original
        assert annual_operating_snapshot(filings,changed,asof=clocks[cutoff])==original;future_cases+=1
        save(out/'snapshots'/(cik+'.json'),dict(states=states,proofs=proof,metadata_error=error,annual_filings=filings,actual_future_fact_rows=later))
        if number%100==0:print('NATIVE_OPERATING_HISTORY',number,flush=True)
        assert shutil.disk_usage(HERE).free>p['storage']['minimum_free_bytes']
    for name,frame in fields.items():frame.to_csv(out/(name+'.csv'))
    mapping={'fund:'+name:frame for name,frame in fields.items()};registry=Registry();raw=registry.compute(p['factor_id'],mapping).where(baseline.notna())
    raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv');save(HERE/'registry_metadata.json',registry.get(p['factor_id']).meta)
    for day in [dates[10],dates[21],dates[34]]:
        changed={k:f.copy()for k,f in mapping.items()}
        for f in changed.values():f.loc[f.index>day]*=17
        left=registry.compute(p['factor_id'],changed).where(baseline.notna()).loc[:day]
        prefix=registry.compute(p['factor_id'],{k:f.loc[:day]for k,f in mapping.items()}).where(baseline.loc[:day].notna())
        pd.testing.assert_frame_equal(raw.loc[:day],left,check_exact=True);pd.testing.assert_frame_equal(left,prefix,check_exact=True)
    mean_sale=(fields['annual_sales_lag12m']+fields['annual_sales_lag24m'])/2;mean_sga=(fields['annual_inventory_lag12m']+fields['annual_inventory_lag24m'])/2
    primary=(fields['annual_sales']-mean_sale)/mean_sale.replace(0,np.nan)-(fields['annual_inventory']-mean_sga)/mean_sga.replace(0,np.nan)
    fallback=(primary.isna()&raw.notna()).sum().sum();primary_count=(primary.notna()&raw.notna()).sum().sum()
    save(HERE/'input_verification.json',dict(historical_issuer_snapshots=snapshots,stock_month_states=stock_months,native_history_months=66,history_clock_labels=clocks,annual_reasons=dict(reasons),source_known_fields=dict(source_counts),metadata_error_issuers=metadata_errors,
        known_by_decision={str(d.date()):int(raw.loc[d].notna().sum())for d in dates},raw_finite_cells=int(raw.notna().sum().sum()),source_primary_cells=int(primary_count),source_fallback_cells=int(fallback),
        original_selected_annual_id_checks=len(archived_comparisons),actual_raw_future_checks=future_cases,actual_future_fact_rows=future_rows,issuers_with_actual_future_rows=future_issuers,registry_prefix_checks=3,
        source_API_firstseen_certified=False,new_financial_requests=0,new_market_requests=0,new_dividend_action_requests=0))
    save(out/'archived_annual_identity_checks.json',archived_comparisons)
    finish(p,fields,raw,labels,dates,codes,registry,out)
    for group in ['owner_hashes','input_hashes']:
        for path,h in frozen[group].items():assert sha(path)==h,path
    for path,h in read(out/'additional_input_hashes.json').items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete_native_history_registry_FA',new_accounts=0,new_benches=0))

if __name__=='__main__':main()
