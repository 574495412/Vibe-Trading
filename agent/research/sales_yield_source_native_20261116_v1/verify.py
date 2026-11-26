"""Independent source selection,Decimal ratio and actual FA readback only."""
from collections import defaultdict,Counter
from datetime import date
from decimal import Decimal,InvalidOperation
from math import fsum,isfinite
import hashlib,sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha,panel
from source_reference import expected_cap


def number(x):
    if isinstance(x,bool):return None
    try:value=Decimal(str(x))
    except(InvalidOperation,ValueError):return None
    return value if value.is_finite()else None


def annual(meta,index,day,asof):
    now=pd.Timestamp(asof)
    known=[r for r in meta.values()if r['available']<=now and r['reportDate']<=day and r['filingDate']<=day]
    if not known:return None,None,[],None
    selected=max(known,key=lambda r:(r['reportDate'],r['available'],r['accessionNumber']))
    if now-selected['available']>pd.Timedelta(days=550)or selected['form']not in {'10-K','10-K/A'}:
        return selected,None,[],None
    rows=[];starts=set();invalid=False
    for r in index[selected['accessionNumber'],selected['reportDate'],selected['form']]:
        try:
            if r.get('filed')and date.fromisoformat(r['filed'])>now.date():continue
            if not r.get('start'):continue
            days=(date.fromisoformat(r['end'])-date.fromisoformat(r['start'])).days+1
            if not 330<=days<=400:continue
        except(TypeError,ValueError):invalid=True;rows.append(r);continue
        rows.append(r)
        if r['unit']=='USD':starts.add(r['start'])
    if invalid or len(starts)!=1:return selected,None,[],None
    start=next(iter(starts));usd=[r for r in rows if r.get('start')==start and r['unit']=='USD']
    values=[number(r.get('val'))for r in usd]
    if not values or any(r.get('filed')!=selected['filingDate']or n is None for r,n in zip(usd,values,strict=True))or len(set(values))>1:
        return selected,None,usd,start
    value=values[0]
    try:valid=isfinite(float(value))and not(float(value)==0 and value!=0)
    except(ValueError,OverflowError):valid=False
    return selected,value if valid else None,usd,start


def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'research_protocol.json');frozen=read(HERE/'implementation_freeze.json');out=HERE/'runtime/analysis'
    hashes={**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}
    for path,h in hashes.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);raw=panel(out/'raw.csv');sales=panel(out/'sales.csv');caps=panel(out/'cap.csv')
    nominal=panel(p['inputs']['nominal']);proxy=read(p['inputs']['reported_proxy']);clocks=read(p['inputs']['snapshot_clocks'])
    pd.testing.assert_frame_equal(sales,panel(p['inputs']['prior_annual_sales']),check_exact=True)
    pd.testing.assert_frame_equal(caps,panel(p['inputs']['prior_admitted_proxy']),check_exact=True)
    state_count=known_sales=known_caps=ratios=exact_rows=selected_ids=future_rows=future_issuers=0;max_error=0.;unknowns=Counter()
    for path in sorted((out/'snapshots').glob('*.json')):
        record=read(path);source=read(__import__('pathlib').Path(p['inputs']['financial_source_root'])/path.name)
        facts_path=next(r for r in source['sources']if r.endswith('/companyfacts.json'));meta={}
        for original in source['sources']:
            if original==facts_path:continue
            obj=read(original);cols=obj['filings']['recent']if'filings'in obj else obj
            for i,form in enumerate(cols['form']):
                if form not in {'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}or cols['filingDate'][i]<'2019-01-01':continue
                r={k:cols[k][i]for k in ['accessionNumber','reportDate','filingDate','acceptanceDateTime']}
                r['form']=form;r['available']=pd.Timestamp(r['acceptanceDateTime'])+pd.Timedelta(hours=1)
                assert r['available'].tzinfo is not None
                if r['accessionNumber']in meta:assert meta[r['accessionNumber']]==r
                meta[r['accessionNumber']]=r
        facts=read(facts_path)['facts'].get('us-gaap',{});index=defaultdict(list)
        for tag in ['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet']:
            for unit,rows in facts.get(tag,{}).get('units',{}).items():
                for r in rows:index[r.get('accn'),r.get('end'),r.get('form')].append(dict(r,tag=tag,unit=unit))
        later=sum(r.get('filed','9999')>'2024-12-31'for rows in index.values()for r in rows)
        # Actual middle decision in the frozen42month calendar is2024-12-31.
        assert later==record['raw_future_rows'];future_rows+=later;future_issuers+=later>0
        cache={}
        for state in record['states']:
            state_count+=1;day=state['decision'];stamp=pd.Timestamp(day);symbol=state['symbol'];asof=clocks[day]['asof']
            proof=record['proofs'][state['proof_sha256']]
            assert hashlib.sha256(__import__('json').dumps(proof,sort_keys=True,allow_nan=False).encode()).hexdigest()==state['proof_sha256']
            if day not in cache:cache[day]=annual(meta,index,day,asof)
            chosen,value,rows,start=cache[day]
            if chosen:
                for key,original in [('accession','accessionNumber'),('period_end','reportDate'),('filed','filingDate'),('form','form')]:assert proof[key]==chosen[original]
                assert pd.Timestamp(proof['available_at'])==chosen['available'];selected_ids+=1
            else:assert proof['reason']=='no_known_annual'
            if start:
                assert proof['annual_start']==start and proof['fields']['sales']['source_rows']==rows;exact_rows+=len(rows)
            assert (value is None)==(proof['sales']is None)
            if value is not None:assert number(proof['sales'])==value and sales.at[stamp,symbol]==float(value);known_sales+=1
            else:assert pd.isna(sales.at[stamp,symbol])
            cap=expected_cap(proxy.get(day,{}).get(path.stem),symbol[:-3],pd.Timestamp(asof),nominal.at[stamp,symbol])
            admitted=state['market_proxy'];cap_good=cap is not None
            assert cap_good==(admitted['status']=='KNOWN_REPORTED_MARKET_PROXY')
            if cap_good:assert Decimal(admitted['value'])==cap and caps.at[stamp,symbol]==float(cap);known_caps+=1
            else:assert pd.isna(caps.at[stamp,symbol])
            eligible=pd.notna(baseline.at[stamp,symbol]);observed=raw.at[stamp,symbol]
            if not(eligible and value is not None and cap_good):
                assert pd.isna(observed);unknowns['baseline_ineligible'if not eligible else'annual_sales_unknown'if value is None else admitted['reason']]+=1
            else:
                expected=float(value/cap);error=abs(expected-observed)
                assert error<=max(1e-12,abs(expected)*1e-12);max_error=max(max_error,error);ratios+=1
    assert state_count==20790 and ratios==int(raw.notna().sum().sum())
    result=read(HERE/'screen_results.json');ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in result['summaries']:
        folder=out/'diagnostics'/split
        # Read exactly as the native CSV-consuming tool did,not rounded panel substitutes.
        factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);labels=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5)
        for day in factor.index:
            valid=[s for s in factor if np.isfinite(factor.at[day,s])and np.isfinite(labels.at[day,s])]
            value=spearmanr([factor.at[day,s]for s in valid],[labels.at[day,s]for s in valid]).statistic
            error=abs(float(observed_ic.loc[day].iloc[0])-value);assert error<1e-12;max_ic=max(max_ic,error);ic_rows+=1
            ordered=sorted(valid,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            equity*=1+np.array([fsum(float(labels.at[day,s])for s in group)/len(group)for group in groups])
            error=float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy())));assert error<1e-12;max_nav=max(max_nav,error);nav_points+=5
    assert ic_rows==28*result['actual_factor_analysis_calls']and nav_points==5*ic_rows
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    if not result['conditional_account_admission']:assert status=='disabled'and benches==0
    for path,h in hashes.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_month_states_checked=state_count,selected_annual_id_checks=selected_ids,
        known_sales_cells=known_sales,known_proxy_cells=known_caps,exact_original_sales_fact_rows=exact_rows,
        independent_Decimal_ratios=ratios,maximum_factor_error=max_error,unknown_reasons=dict(unknowns),
        issuers_with_actual_future_rows=future_issuers,actual_future_rows=future_rows,actual_IC_rows=ic_rows,
        actual_group_NAV_points=nav_points,maximum_IC_error=max_ic,maximum_NAV_error=max_nav,
        actual_SQLite_status=status,actual_bench_rows=benches,prior_sales_and_proxy_panels_byte_value_exact=True,
        source_original_paper_replication=False,no_independent_account_engine=True,goal_complete=False))
    print('VERIFIED_SALES',state_count,ratios,ic_rows,nav_points,status,benches,flush=True)


if __name__=='__main__':main()
