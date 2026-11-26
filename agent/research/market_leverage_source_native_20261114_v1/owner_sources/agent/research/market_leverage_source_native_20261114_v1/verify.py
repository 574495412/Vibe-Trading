"""Independent raw liabilities,Decimal ratios and actual native FA audit."""
from collections import Counter
from datetime import date
from decimal import Decimal,InvalidOperation
from math import fsum,isfinite
from pathlib import Path
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha

def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def num(x):
    if isinstance(x,bool):return None
    try:n=Decimal(str(x))
    except(InvalidOperation,ValueError):return None
    return n if n.is_finite()else None

def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json');out=HERE/'runtime/analysis'
    hashes={**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}
    for path,h in hashes.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);raw=panel(out/'raw.csv');clocks=read(p['inputs']['snapshot_clocks']);cap=panel(out/'cap.csv')
    pd.testing.assert_frame_equal(cap,panel(HERE.parent/'intangible_source_native_20261113_v1/runtime/reported_market_proxy.csv'),check_exact=True)
    count=ratios=source_fields=future_sources=future_rows=0;max_error=0.;unknowns=Counter()
    for path in sorted((out/'snapshots').glob('*.json')):
        record=read(path);source=read(Path(p['inputs']['financial_source_root'])/path.name)
        facts=read(next(f for f in source['sources']if f.endswith('/companyfacts.json')))
        units=facts.get('facts',{}).get('us-gaap',{}).get('Liabilities',{}).get('units',{})
        allrows=[dict(row,unit=unit,tag='Liabilities')for unit,rows in units.items()for row in rows]
        nfuture=sum(r.get('filed','9999')>'2024-12-31'for r in allrows)
        assert nfuture==record['raw_future_rows'];future_rows+=nfuture;future_sources+=bool(nfuture)
        for state in record['states']:
            count+=1;day=pd.Timestamp(state['decision']);now=pd.Timestamp(clocks[state['decision']]['asof']);symbol=state['symbol']
            original=source['states'].get(state['decision'],{});assert original==state['selected_state']
            annual=source['annual_records'].get(original.get('accession'))if original.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
            proof=record['proofs'][state['proof_sha256']]
            assert hashlib.sha256(json.dumps(proof,sort_keys=True,allow_nan=False).encode()).hexdigest()==state['proof_sha256']
            good=bool(annual and annual.get('annual_start')and annual.get('period_end')and not annual.get('annual_start_conflict',True));value=None
            if good:
                start,end=date.fromisoformat(annual['annual_start']),date.fromisoformat(annual['period_end']);at=pd.Timestamp(annual['available_at'])
                good=330<=(end-start).days+1<=400 and end<=now.date()and at<=now<=at+pd.Timedelta(days=550)and annual['form']in ['10-K','10-K/A']
            assert (proof['field']is not None)==good
            if good:
                rows=[]
                for r in allrows:
                    try:known=bool(r.get('filed')and date.fromisoformat(r['filed'])<=now.date())
                    except(TypeError,ValueError):known=False
                    if known and r.get('accn')==annual['accession']and r.get('form')==annual['form']and r.get('end')==annual['period_end']and r.get('start')is None and r['unit']=='USD':rows.append(r)
                values=[num(r.get('val'))for r in rows];good=bool(values)and all(v is not None for v in values)and len(set(values))==1
                value=values[0]if good else None
                if good:
                    try:good=value>=0 and isfinite(float(value))and not(float(value)==0 and value!=0)
                    except(OverflowError,ValueError):good=False
                field=proof['field'];assert field['source_rows']==rows and (field['status']=='known')==good
                if good:assert num(field['value'])==value;source_fields+=1
            assert bool(good)==(proof['status']=='KNOWN_REPORTED_LIABILITIES'),(path.name,state['decision'],proof['reason'])
            if good:assert num(proof['value'])==value
            quoted=state['market_proxy'];cap_good=quoted['status']=='KNOWN_REPORTED_MARKET_PROXY'
            assert cap_good==bool(np.isfinite(cap.at[day,symbol]))
            if cap_good:assert float(quoted['value'])==cap.at[day,symbol]
            eligible=bool(pd.notna(baseline.at[day,symbol]));observed=raw.at[day,symbol]
            if not(eligible and good and cap_good):
                assert pd.isna(observed);unknowns['baseline_ineligible'if not eligible else proof['reason']if not good else quoted['reason']]+=1
            else:
                expected=float(value/Decimal(str(cap.at[day,symbol])));difference=abs(expected-observed)
                assert difference<=max(1e-12,abs(expected)*1e-12),(symbol,state['decision'],difference)
                max_error=max(max_error,difference);ratios+=1
    assert count==20790 and ratios==int(raw.notna().sum().sum())
    result=read(HERE/'screen_results.json');ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in result['summaries']:
        folder=out/'diagnostics'/split
        factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);labels=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5)
        for day in factor.index:
            valid=[s for s in factor if np.isfinite(factor.at[day,s])and np.isfinite(labels.at[day,s])]
            ic=spearmanr([factor.at[day,s]for s in valid],[labels.at[day,s]for s in valid]).statistic
            delta=abs(float(observed_ic.loc[day].iloc[0])-ic);assert delta<1e-12;max_ic=max(max_ic,delta);ic_rows+=1
            ordered=sorted(valid,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            equity*=1+np.array([fsum(float(labels.at[day,s])for s in group)/len(group)for group in groups])
            delta=float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy())));assert delta<1e-12;max_nav=max(max_nav,delta);nav_points+=5
    assert ic_rows==(84 if result['actual_factor_analysis_calls']==3 else 0)and nav_points==5*ic_rows
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0];benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    if not result['conditional_account_admission']:assert status=='disabled'and benches==0
    for path,h in hashes.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(stock_month_states_checked=count,known_source_field_cells_checked=source_fields,eligible_Decimal_ratios_checked=ratios,maximum_factor_error=max_error,unknown_reasons=unknowns,issuers_with_actual_future_rows=future_sources,actual_future_rows=future_rows,reported_market_proxy_panel_exactly_matches_prior_native_admission=True,independent_contemporaneous_market_equity_certified=False,actual_IC_rows_verified=ic_rows,actual_group_NAV_points_verified=nav_points,maximum_IC_error=max_ic,maximum_group_NAV_error=max_nav,isolated_SQLite_status=status,actual_bench_rows=benches,no_independent_funded_return_engine=True,historical_firstseen_certified=False,goal_complete=False))
    print('INDEPENDENT_LEVERAGE_VERIFIED',count,source_fields,ratios,ic_rows,nav_points,status,benches,flush=True)

if __name__=='__main__':main()
