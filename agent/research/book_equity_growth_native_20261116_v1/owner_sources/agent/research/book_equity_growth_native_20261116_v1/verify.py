"""Independent original filing selection,calendar-lag ratios and FA audit."""
from collections import defaultdict,Counter
from pathlib import Path
from decimal import Decimal
from math import fsum,sqrt
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from scipy.stats import spearmanr
from common import HERE,read,save,sha,panel
from source_reference import FIELDS,point


def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'research_protocol.json');f=read(HERE/'implementation_freeze.json');out=HERE/'runtime/analysis'
    for path,d in {**f['owner_hashes'],**f['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==d,path
    history=panel(out/'equity_history.csv');current=panel(out/'conditional_common_equity.csv');lag=panel(out/'conditional_common_equity_lag12m.csv')
    raw=panel(out/'raw.csv');base=panel(p['inputs']['baseline']);dates=base.index
    cal=xcals.get_calendar('XNYS',start='2022-02-20',end='2026-09-10');schedule=cal.schedule.loc['2022-03-01':'2026-08-31']
    ends=schedule.groupby(schedule.index.to_period('M')).tail(1)
    assert history.index.equals(ends.index)and len(history)==54
    expected_history={};count=selected_ids=known=negative=source_rows=future_rows=future_issuers=0
    methods=Counter()
    for path in sorted((out/'issuers').glob('*.json')):
        record=read(path);source=read(Path(p['inputs']['financial_source_root'])/path.name)
        facts_path=next(s for s in source['sources']if s.endswith('/companyfacts.json'));meta={}
        for original in source['sources']:
            if original==facts_path:continue
            obj=read(original);cols=obj['filings']['recent']if'filings'in obj else obj
            for i,form in enumerate(cols['form']):
                if form not in {'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}or cols['filingDate'][i]<'2019-01-01':continue
                r={key:cols[key][i]for key in ['accessionNumber','reportDate','filingDate','acceptanceDateTime']}
                r['form']=form;r['available']=pd.Timestamp(r['acceptanceDateTime'])+pd.Timedelta(hours=1)
                assert r['available'].tzinfo is not None
                if r['accessionNumber']in meta:assert meta[r['accessionNumber']]==r
                meta[r['accessionNumber']]=r
        gaap=read(facts_path).get('facts',{}).get('us-gaap',{});index=defaultdict(list)
        for tag in FIELDS:
            for unit,rows in gaap.get(tag,{}).get('units',{}).items():
                for r in rows:index[r.get('accn'),r.get('end'),r.get('form'),tag].append(dict(r,unit=unit,tag=tag))
        later=sum(isinstance(r.get('filed'),str)and r['filed']>'2024-12-31'for rows in index.values()for r in rows)
        assert later==record['actual_future_rows'];future_rows+=later;future_issuers+=later>0
        for state in record['states']:
            count+=1;day=state['decision'];stamp=pd.Timestamp(day);symbol=state['symbol'];now=pd.Timestamp(ends.at[stamp,'close'])
            assert pd.Timestamp(state['asof'])==now
            proof=record['proofs'][state['proof_sha256']]
            assert hashlib.sha256(json.dumps(proof,sort_keys=True,allow_nan=False).encode()).hexdigest()==state['proof_sha256']
            candidates=[r for r in meta.values()if r['available']<=now and r['reportDate']<=day and r['filingDate']<=day]
            value=None;method=None
            if candidates:
                selected=max(candidates,key=lambda r:(r['reportDate'],r['available'],r['accessionNumber']));selected_ids+=1
                for key,name in [('accession','accessionNumber'),('period_end','reportDate'),('filed','filingDate'),('form','form')]:assert proof[key]==selected[name]
                assert pd.Timestamp(proof['available_at'])==selected['available']
                if selected['form']in {'10-K','10-K/A'}and now-selected['available']<=pd.Timedelta(days=550):
                    facts=[]
                    for tag in FIELDS:
                        status,amount,rows=point(index[selected['accessionNumber'],selected['reportDate'],selected['form'],tag],tag,selected,now)
                        native=proof['fields'][tag];assert native['status']==status and native['source_rows']==rows
                        assert (native['value']is None)if amount is None else Decimal(native['value'])==amount
                        facts.append((status,amount));source_rows+=len(rows)
                    direct,parent,issued,par,outstanding,liquidation=facts
                    derived=parent[1]if all(v[0]=='known'for v in [parent,issued,par])and issued[1]==0 and par[1]==0 and all(v[0]=='missing'or v[0]=='known'and v[1]==0 for v in [outstanding,liquidation])else None
                    if direct[0]=='known'and(derived is None or direct[1]==derived):value=direct[1];method='literal_common_equity'
                    elif direct[0]=='missing'and derived is not None:value=derived;method='explicit_no_issued_preferred_identity'
            assert (value is not None)==(proof['status']=='KNOWN_COMMON_EQUITY')
            if value is None:assert proof['value']is None and pd.isna(history.at[stamp,symbol])
            else:
                assert Decimal(proof['value'])==value and float(value)==history.at[stamp,symbol]and proof['method']==method
                known+=1;negative+=value<0;methods[method]+=1
            expected_history[symbol,stamp.to_period('M')]=value
    assert count==54*495
    ratios=0;max_error=0.
    for day in dates:
        month=day.to_period('M')
        for symbol in base:
            now=expected_history[symbol,month];before=expected_history[symbol,month-12]
            for expected,observed in [(now,current.at[day,symbol]),(before,lag.at[day,symbol])]:
                assert pd.isna(observed)if expected is None else float(expected)==observed
            observed=raw.at[day,symbol]
            if now is None or before is None or now<=0 or before<=0 or pd.isna(base.at[day,symbol]):assert pd.isna(observed)
            else:
                expected=float(-now/before);error=abs(expected-observed)
                assert error<=max(1e-12,abs(expected)*1e-12);max_error=max(max_error,error);ratios+=1
    assert ratios==int(raw.notna().sum().sum())
    pd.testing.assert_frame_equal(history.loc[dates],panel(p['inputs']['prior_common_panel']),check_exact=True)
    screen=read(HERE/'screen_results.json');ic_rows=nav_points=0;max_ic=max_nav=0.;summary_checks=[]
    for split,summary in screen['summaries'].items():
        folder=out/'diagnostics'/split;factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);labels=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        ic=panel(folder/'analysis/ic_series.csv');nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5);values=[]
        for day in factor.index:
            shared=[s for s in factor if np.isfinite(factor.at[day,s])and np.isfinite(labels.at[day,s])]
            correlation=spearmanr([factor.at[day,s]for s in shared],[labels.at[day,s]for s in shared]).statistic
            error=abs(float(ic.loc[day].iloc[0])-correlation);assert error<1e-12;max_ic=max(max_ic,error);ic_rows+=1;values.append(correlation)
            ordered=sorted(shared,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            equity*=1+np.array([fsum(float(labels.at[day,s])for s in group)/len(group)for group in groups])
            error=float(np.max(np.abs(equity-nav.loc[day].to_numpy())));assert error<1e-12;max_nav=max(max_nav,error);nav_points+=5
        mean=fsum(values)/len(values);std=sqrt(fsum((v-mean)**2 for v in values)/(len(values)-1))
        expected=dict(ic_mean=round(mean,6),ic_std=round(std,6),ir=round(mean/std,4),ic_positive_ratio=round(sum(v>0 for v in values)/len(values),4),ic_count=len(values))
        assert expected==summary;summary_checks.append(dict(split=split,exact_summary_match=True))
    artifact=read(out/'sdm_registration.json')['artifact']
    with sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        status,horizon=db.execute('SELECT status,decay_horizon FROM artifacts WHERE id=?',(artifact['id'],)).fetchone();benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert horizon==252 and benches==0
    if not screen['conditional_account_admission']:assert status=='disabled'
    for path,d in {**f['owner_hashes'],**f['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==d,path
    save(HERE/'independent_verification.json',dict(historical_stock_month_states=count,selected_filing_identity_checks=selected_ids,
        known_history_cells=known,known_negative_history_cells=negative,raw_source_rows_checked=source_rows,methods=dict(methods),
        exact_calendar_lag_input_cells=2*42*495,independent_Decimal_ratios=ratios,max_ratio_error=max_error,
        actual_future_fact_rows=future_rows,issuers_with_actual_future_rows=future_issuers,
        actual_IC_rows=ic_rows,actual_group_NAV_points=nav_points,max_IC_error=max_ic,max_NAV_error=max_nav,
        independent_summary_checks=summary_checks,actual_SQLite_status=status,actual_bench_rows=benches,registration_decay_horizon=252,
        prior42common_values_exact=True,no_independent_account_engine=True,goal_complete=False))
    print('VERIFIED_CHEQ',count,ratios,ic_rows,nav_points,status,benches,flush=True)


if __name__=='__main__':main()
