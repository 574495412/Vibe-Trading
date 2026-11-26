"""Independent raw annual contexts, Decimal ratios, actual FA and SQLite audit."""
from collections import Counter
from datetime import date,timedelta,datetime,timezone
from decimal import Decimal,InvalidOperation
from math import isfinite,fsum
import hashlib,sqlite3

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE,read,sha,save
from src.factors.registry import Registry

TAG='PaymentsToAcquirePropertyPlantAndEquipment'


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')
def number(v):
    try:
        x=Decimal(str(v));return x if x.is_finite()and isfinite(float(x))and not(float(x)==0 and x!=0)else None
    except (InvalidOperation,OverflowError,ValueError):return None


def main():
    frozen=read(HERE/'implementation_freeze.json');p=read(HERE/'protocol.json');out=HERE/'runtime/analysis'
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    baseline=panel(p['inputs']['baseline']);raw=panel(out/'raw.csv');clocks=read(p['inputs']['snapshot_clocks'])
    statuses=source_cells=ratios=stock_states=0;future_sources=future_rows=0;unknowns=Counter();error=0.
    for path in sorted((out/'snapshots').glob('*.json')):
        issuer=read(path);source=read(__import__('pathlib').Path(p['inputs']['financial_source_root'])/path.name)
        facts=read(next(f for f in source['sources']if f.endswith('/companyfacts.json')))
        units=facts.get('facts',{}).get('us-gaap',{}).get(TAG,{}).get('units',{})
        allrows=[dict(r,unit=unit)for unit,rows in units.items()for r in rows]
        nfuture=sum(r.get('filed','9999')>'2024-12-31'for r in allrows);future_sources+=bool(nfuture);future_rows+=nfuture
        assert nfuture==issuer['raw_future_rows']
        for record in issuer['states']:
            label=record['decision'];state=source['states'].get(label,{})
            assert record['selected_state']==state
            proof=issuer['proofs'][record['proof_sha256']]
            import json
            assert hashlib.sha256(json.dumps(proof,sort_keys=True,allow_nan=False).encode()).hexdigest()==record['proof_sha256']
            annual=source['annual_records'].get(state.get('accession'))if state.get('status')=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED'else None
            now=pd.Timestamp(clocks[label]['asof']);good=bool(annual and annual.get('annual_start')and annual.get('period_end')and not annual.get('annual_start_conflict',True))
            values=[]
            if good:
                start,end=date.fromisoformat(annual['annual_start']),date.fromisoformat(annual['period_end']);available=pd.Timestamp(annual['available_at'])
                good=(330<=(end-start).days+1<=400 and end<=now.date()and available<=now<=available+pd.Timedelta(days=550)
                    and annual['form']in['10-K','10-K/A'])
                visible=[r for r in allrows if r.get('accn')==annual['accession']and r.get('form')==annual['form']
                    and r.get('filed')and date.fromisoformat(r['filed'])<=now.date()]
                periods=[(annual['annual_start'],annual['period_end'])]
                for _ in range(2):
                    wanted=(date.fromisoformat(periods[-1][0])-timedelta(days=1)).isoformat()
                    choices=set()
                    for row in visible:
                        try:
                            s,e=date.fromisoformat(row['start']),date.fromisoformat(row['end'])
                            if row['end']==wanted and 330<=(e-s).days+1<=400:choices.add((row['start'],row['end']))
                        except (KeyError,TypeError,ValueError):continue
                    if len(choices)!=1:good=False;break
                    periods.append(choices.pop())
                if len(periods)==3:
                    for name,(start,end)in zip(['current','lag1','lag2'],periods):
                        rows=[r for r in visible if r['unit']=='USD'and r.get('start')==start and r.get('end')==end]
                        numbers=[number(r.get('val'))for r in rows]
                        value=numbers[0]if numbers and None not in numbers and len(set(numbers))==1 else None
                        values.append(value)
                        if value is None or value<0:good=False
                        if proof['status']=='KNOWN_REPORTED_CAPEX':
                            field=proof['fields'][name];assert Decimal(field['value'])==value
                            assert field['source_rows']==[dict(r,tag=TAG)for r in rows]
                            assert (field['start'],field['end'])==(start,end);source_cells+=1
                    if values[-1]is None or values[-1]<=0:good=False
            assert good==(proof['status']=='KNOWN_REPORTED_CAPEX'),(path.name,label,proof['reason'])
            statuses+=1
            for symbol in record['symbols']:
                stock_states+=1;got=raw.at[pd.Timestamp(label),symbol]
                if pd.isna(baseline.at[pd.Timestamp(label),symbol]):unknowns['baseline_ineligible']+=1;assert pd.isna(got)
                elif not good:unknowns[proof['reason']]+=1;assert pd.isna(got)
                else:
                    expected=float(-(values[0]/values[2]-1));difference=abs(expected-got)
                    assert difference<1e-10,(label,symbol,difference);error=max(error,difference);ratios+=1
    result=read(HERE/'screen_results.json');assert statuses==stock_states==20790 and ratios==result['raw_finite_cells']
    inputs={'fund:annual_reported_capex':panel(out/'current.csv'),'fund:reported_capex_lag2y':panel(out/'lag2.csv')}
    registry=Registry();original=registry.compute(p['factor_id'],inputs);prefixes=[]
    for cutoff in [raw.index[0],raw.index[20],raw.index[-1]]:
        changed={k:v.copy()for k,v in inputs.items()}
        changed['fund:annual_reported_capex'].loc[changed['fund:annual_reported_capex'].index>cutoff]*=7
        changed['fund:reported_capex_lag2y'].loc[changed['fund:reported_capex_lag2y'].index>cutoff]*=13
        pd.testing.assert_frame_equal(original.loc[:cutoff],registry.compute(p['factor_id'],changed).loc[:cutoff],check_exact=True)
        pd.testing.assert_frame_equal(original.loc[:cutoff],registry.compute(p['factor_id'],{k:v.loc[:cutoff]for k,v in inputs.items()}),check_exact=True)
        prefixes.append(str(cutoff.date()))
    ic_rows=nav_points=0;max_ic=max_nav=0.
    for split in ['all','first_half','second_half']:
        folder=out/'diagnostics'/split;factor=panel(folder/'factor.csv');labels=panel(folder/'returns.csv')
        observed_ic=panel(folder/'analysis/ic_series.csv');observed_nav=panel(folder/'analysis/group_equity.csv');equity=np.ones(5)
        for day in factor.index:
            valid=[s for s in factor if np.isfinite(factor.at[day,s])and np.isfinite(labels.at[day,s])]
            ic=spearmanr([factor.at[day,s]for s in valid],[labels.at[day,s]for s in valid]).statistic
            diff=abs(float(observed_ic.loc[day].iloc[0])-ic);assert diff<1e-12;max_ic=max(max_ic,diff);ic_rows+=1
            ordered=sorted(valid,key=lambda s:factor.at[day,s]);groups=[[]for _ in range(5)]
            for rank,symbol in enumerate(ordered,1):groups[min(4,max(0,(5*(rank-1)-1)//(len(ordered)-1)))].append(symbol)
            equity*=1+np.array([fsum(float(labels.at[day,s])for s in group)/len(group)for group in groups])
            diff=float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy())));assert diff<1e-12;max_nav=max(max_nav,diff);nav_points+=5
    assert ic_rows==84 and nav_points==420
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0];count=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert status=='disabled'and count==0 and not result['conditional_account_admission']
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    save(HERE/'independent_verification.json',dict(issuer_month_statuses_checked=statuses,stock_month_states_checked=stock_states,
        known_source_field_cells_checked=source_cells,eligible_Decimal_ratios_checked=ratios,maximum_factor_error=error,
        unknown_reasons=dict(unknowns),issuers_with_actual_future_rows=future_sources,actual_future_rows=future_rows,
        native_Registry_future_prefixes=prefixes,actual_IC_rows_verified=ic_rows,actual_group_NAV_points_verified=nav_points,
        maximum_IC_error=max_ic,maximum_group_NAV_error=max_nav,isolated_SQLite_status=status,actual_bench_rows=count,
        no_independent_funded_return_engine=True,historical_firstseen_certified=False,goal_complete=False))
    print('INDEPENDENT_CAPEX_VERIFIED',statuses,source_cells,ratios,ic_rows,nav_points,status,count,flush=True)


if __name__=='__main__':main()
