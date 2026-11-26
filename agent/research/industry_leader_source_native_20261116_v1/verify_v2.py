"""Independent raw inputs, literal source ranks and native diagnostic audit.

Does not import the new native input/factor modules or simulate funded returns.
"""
from collections import Counter
from decimal import Decimal
from math import fsum,sqrt
from pathlib import Path
import sqlite3

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from freeze import HERE,RESEARCH,read,save,sha

def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def positive(x):
    if isinstance(x,bool)or x is None:return None
    try:n=Decimal(str(x))
    except Exception:return None
    return n if n.is_finite()and n>0 else None

def cap_value(row,now,day,symbol,quote):
    if not row or row.get('lifecycle_exclusion')or row.get('market_proxy_unknown_reason'):return None
    if row.get('symbols')!=[symbol]:return None
    snapshot=pd.Timestamp(row['asof'])
    if snapshot>now or snapshot.date()!=day.date()or(snapshot.year,snapshot.month)!=(now.year,now.month):return None
    shares=row['reported_shares'];rolled=row['rolled_shares']
    if shares['status']!='AVAILABLE_REPORTED_SHARES'or rolled['status']!='AVAILABLE_SPLIT_ROLLED_REPORTED_SHARES':return None
    if pd.Timestamp(shares['available_at'])>snapshot:return None
    age=(now.date()-pd.Timestamp(shares['observation_date']).date()).days
    if not 0<=age<=183 or shares['unit']!='shares':return None
    raw=positive(shares['value']);qty=positive(rolled['value']);px=positive(row['nominal_quote']);cap=positive(row['market_value_proxy'])
    if any(v is None for v in[raw,qty,px,cap])or cap!=qty*px:return None
    if positive(quote)!=px or raw!=int(raw)or shares.get('tag')!='dei:EntityCommonStockSharesOutstanding':return None
    if(not shares.get('report_date')or not shares.get('filed_date')
       or not shares['report_date']<=shares['observation_date']<=shares['filed_date']
       or shares.get('form')not in{'10-K','10-K/A','10-Q','10-Q/A','20-F','20-F/A','40-F','40-F/A'}):return None
    facts=shares.get('source_rows',[])
    if not facts or any(r.get('accn')!=shares.get('accession')or r.get('form')!=shares.get('form')
        or r.get('start')is not None or r.get('end')!=shares.get('observation_date')
        or positive(r.get('val'))!=raw or r.get('filed')!=shares['filed_date']
        or pd.Timestamp(r['filed']).date()>now.date()for r in facts):return None
    quantity=raw;previous=shares['observation_date']
    for event in rolled.get('events',[]):
        ratio=positive(event.get('ratio'));session=event.get('session')
        if(event.get('symbol')!=symbol or event.get('kind')!='INTEGER_FORWARD_SPLIT_MODEL'
            or not isinstance(session,str)or not previous<session<=str(day.date())
            or ratio is None or ratio<2 or ratio!=int(ratio)):return None
        quantity*=ratio;previous=session
    if quantity!=qty:return None
    return float(cap)

def main():
    assert not(HERE/'independent_verification.json').exists()
    frozen=read(HERE/'implementation_freeze.json');p=read(HERE/'protocol.json');out=HERE/'runtime'
    for path,h in {**frozen['files'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    paths={k:Path(v['path'])for k,v in p['inputs'].items()}
    baseline=panel(paths['baseline']);raw=panel(out/'raw.csv');nominal=panel(out/'nominal_close.csv')
    literal_quotes=pd.read_csv(out/'nominal_close.csv',index_col=0,parse_dates=True,dtype=str,keep_default_na=False)
    fields={n:panel(out/(n+'.csv'))for n in['close','monthly_price_return','industry_ff48','market_value_proxy']}
    snapshots=read(paths['share_snapshots']);headers=read(paths['header_classifications']);mapping=read(paths['ff48_mapping'])
    members=read(paths['members'])['members'];clocks=read(paths['decision_clocks']);prices=panel(paths['price']);blocked=panel(paths['nonordinary']).astype(bool)
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31');expected_returns=baseline*np.nan;expected_codes=expected_returns.copy();expected_caps=expected_returns.copy()
    cells=cap_cells=class_cells=return_cells=0;max_formation=0.;identities=set()
    for day in baseline.index:
        now=pd.Timestamp(clocks[str(day.date())]['asof']);prior=day.to_period('M')-1
        start=cal.sessions_in_range(prior.start_time,prior.end_time.normalize())[-1]
        for symbol in baseline.columns:
            cells+=1;member=members[symbol[:-3]];cik=member['issuer_cik'];identities.add(cik)
            header=headers.get(cik);code=None
            if header and header.get('unknown_reason')is None and pd.Timestamp(header['available_at'])<=now:
                code=mapping.get(header.get('sic'))
            if code is None:assert pd.isna(fields['industry_ff48'].at[day,symbol])
            else:
                assert fields['industry_ff48'].at[day,symbol]==code;expected_codes.at[day,symbol]=code;class_cells+=1
            value=cap_value(snapshots.get(str(day.date()),{}).get(cik),now,day,symbol[:-3],literal_quotes.at[day,symbol])
            actual=fields['market_value_proxy'].at[day,symbol]
            if value is None:assert pd.isna(actual),(day,symbol,actual)
            else:
                assert actual==value,(day,symbol,actual,value);expected_caps.at[day,symbol]=value;cap_cells+=1
            window=prices.loc[start:day,symbol];good=np.isfinite(window).all()and window.gt(0).all()and not blocked.loc[window.index[1:],symbol].any()
            if not good:assert pd.isna(fields['monthly_price_return'].at[day,symbol])
            else:
                ret=window.iloc[-1]/window.iloc[0]-1;error=abs(ret-fields['monthly_price_return'].at[day,symbol]);assert error<1e-14
                expected_returns.at[day,symbol]=ret;return_cells+=1;max_formation=max(max_formation,error)
    expected=baseline*np.nan;groups=leader_observations=exact_boundary=0;group_support=[];max_factor=0.
    for day in baseline.index:
        for group in sorted(expected_codes.loc[day].dropna().unique()):
            names=[s for s in baseline if expected_codes.at[day,s]==group]
            known=[s for s in names if pd.notna(expected_caps.at[day,s])]
            ranks={}
            for s in known:
                value=expected_caps.at[day,s];less=sum(expected_caps.at[day,k]<value for k in known);equal=sum(expected_caps.at[day,k]==value for k in known)
                ranks[s]=(less+(equal+1)/2)/len(known)
            leaders=[s for s in known if ranks[s]>.7];observed=[s for s in leaders if pd.notna(expected_returns.at[day,s])]
            recipients=[s for s in known if ranks[s]<.7];boundary=[s for s in known if ranks[s]==.7]
            groups+=1;leader_observations+=len(observed);exact_boundary+=len(boundary)
            group_support.append(dict(day=str(day.date()),ff48=int(group),classified=len(names),known_caps=len(known),leaders=len(leaders),observed_leaders=len(observed),recipients=len(recipients),boundary=len(boundary)))
            if observed:
                value=fsum(expected_returns.at[day,s]for s in observed)/len(observed)
                for s in recipients:
                    if(pd.notna(expected_returns.at[day,s])and pd.notna(nominal.at[day,s])and nominal.at[day,s]>0 and pd.notna(baseline.at[day,s])):expected.at[day,s]=value
    assert expected.notna().equals(raw.notna())
    for day in raw.index:
        for symbol,value in raw.loc[day].dropna().items():
            error=abs(value-expected.at[day,symbol]);assert error<1e-13;max_factor=max(max_factor,error)
    save(out/'independent_group_support.json',group_support)
    pd.testing.assert_frame_equal(panel(out/'matched_baseline.csv'),baseline.where(raw.notna()),check_exact=True)
    labels=panel(paths['labels']);label_cells=0;max_label=0.
    prior_mask=read(RESEARCH/'dollar_volume_source_native_20261115_v1/protocol.json')['inputs']['labels']
    assert sha(prior_mask['path'])==prior_mask['sha256']and labels.notna().equals(panel(prior_mask['path']).notna())
    for day in labels.index:
        month=day.to_period('M')+1;end=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]
        for symbol,value in labels.loc[day].dropna().items():
            window=prices.loc[day:end,symbol];assert np.isfinite(window).all()and window.gt(0).all()and not blocked.loc[window.index[1:],symbol].any()
            error=abs(window.iloc[-1]/window.iloc[0]-1-value);assert error<1e-14;max_label=max(max_label,error);label_cells+=1
    assert label_cells==20314
    ic_cells=group_cells=0;max_ic=max_nav=0.;diagnostics=[]
    for entry in read(out/'factor_receipts.json'):
        folder=out/'diagnostics'/entry['policy']/entry['split'];factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);target=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        actual_ic=panel(folder/'analysis/ic_series.csv').iloc[:,0];actual_nav=panel(folder/'analysis/group_equity.csv');nav=np.ones(5);values=[]
        for day in factor.index:
            common=[s for s in factor if pd.notna(factor.at[day,s])and pd.notna(target.at[day,s])]
            f=[factor.at[day,s]for s in common];y=[target.at[day,s]for s in common];ic=float(spearmanr(f,y).statistic);values.append(ic)
            error=abs(ic-actual_ic.at[day]);assert error<1e-13;max_ic=max(max_ic,error);ic_cells+=1
            ordered=sorted(range(len(common)),key=lambda j:(f[j],j));n=len(ordered)
            for g in range(5):
                members_group=[y[ordered[j]]for j in range(n)if(j+1>=1+g*(n-1)/5 if g==0 else j+1>1+g*(n-1)/5)and j+1<=1+(g+1)*(n-1)/5]
                nav[g]*=1+fsum(members_group)/len(members_group);error=abs(nav[g]-actual_nav.at[day,'Group_'+str(g+1)])
                assert error<2e-13;max_nav=max(max_nav,error);group_cells+=1
        a=np.asarray(values);std=float(a.std(ddof=1));summary=dict(ic_mean=round(float(a.mean()),6),ic_std=round(std,6),ir=round(float(a.mean())/std,4),ic_positive_ratio=round(float((a>0).mean()),4),ic_count=len(a))
        assert summary==read(folder/'analysis/ic_summary.json');diagnostics.append(dict(policy=entry['policy'],split=entry['split'],summary=summary))
    dedup=read(out/'deduplication.json')
    for path,h in dedup['peer_hashes'].items():assert sha(path)==h,path
    financial=read(paths['baseline_readback'])['original14financial_files_exact']
    for path,h in financial.items():assert sha(path)==h,path
    result=read(HERE/'screen_results.json');artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0];benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    db.close();assert benches==0 and status==('created'if result['conditional_account_admission']else'disabled')
    for path,h in {**frozen['files'],**frozen['input_hashes']}.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_decisions=cells,issuers=len(identities),classified_stock_months=class_cells,known_cap_cells=cap_cells,
        verified_formation_return_cells=return_cells,maximum_formation_error=max_formation,FF48_group_months=groups,observed_leader_instances=leader_observations,
        exact_seventieth_percentile_stock_months=exact_boundary,native_factor_cells=int(raw.notna().sum().sum()),max_factor_error=max_factor,
        verified_nominal_price_labels=label_cells,max_label_error=max_label,IC_cells_checked=ic_cells,group_NAV_cells_checked=group_cells,
        max_IC_error=max_ic,max_group_NAV_error=max_nav,diagnostics=diagnostics,actual_SQLite_status=status,actual_bench_rows=benches,
        original_financial_files_exact=len(financial),account_CAGR=None,account_max_drawdown=None,
        independent_funded_return_engine=False,independent_OOS=False,goal_complete=False,orders=0,services_changed=False))
    print('INDEPENDENT_LEADER_VERIFIED',cells,groups,ic_cells,group_cells,flush=True)

if __name__=='__main__':main()
