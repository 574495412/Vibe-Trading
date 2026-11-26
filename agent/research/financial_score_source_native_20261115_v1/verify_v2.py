"""Independent selected state, source-point values, existing ratio and native FA."""
from datetime import datetime,timezone
from decimal import Decimal
import math
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import exchange_calendars as xcals
from common import HERE,read,save,sha
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    assert not(HERE/'independent_verification.json').exists();p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');out=HERE/'runtime'
    for group in ['owner_hashes','input_hashes','raw_source_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    baseline=panel(p['inputs']['baseline']['path']);cash=panel(out/'cash.csv');assets=panel(out/'assets.csv');raw=panel(out/'raw.csv');clocks=read(out/'decision_clocks.json')
    states=known=fieldrows=0;method_counts={};maxratio=0.
    for path in sorted((out/'issuers').glob('*.json')):
        data=read(path);records=data['records'];gaap=read(HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/data['cik']/'companyfacts.json')['facts'].get('us-gaap',{})
        for day,actual in data['snapshots'].items():
            now=pd.Timestamp(clocks[day]);eligible=[r for r in records if pd.Timestamp(r['available_at'])<=now and pd.Timestamp(r['period_end']).date()<=now.date()];states+=1
            if not eligible:assert actual['status']=='NO_KNOWN_QUARTER';continue
            chosen=max(eligible,key=lambda r:(r['period_end'],r['available_at'],r['accession']));pub=pd.Timestamp(chosen['available_at']).tz_convert('America/New_York');local=now.tz_convert('America/New_York')
            delta=(local.year-pub.year)*12+local.month-pub.month
            assert actual['accession']==chosen['accession']and actual['period_end']==chosen['period_end']and actual['available_at']==chosen['available_at']
            expected_status='EXPIRED_PUBLICATION_MONTH'if not 0<=delta<=2 else'STALE_QUARTER'if(now.date()-pd.Timestamp(chosen['period_end']).date()).days>183 else chosen['status']
            assert actual['status']==expected_status,(data['cik'],day)
            if actual['status']!='AVAILABLE':
                assert actual['cash_investments']is None
                for symbol in [s+'.US'for s in data['symbols']if s+'.US'in cash]:assert pd.isna(cash.at[pd.Timestamp(day),symbol])
                continue
            fields=chosen['fields'];known+=1
            def value(tag):
                r=fields[tag];assert r['status']=='known';values=[]
                for row in r['source_rows']:
                    assert row['unit']=='USD'and row.get('start')is None and row['end']==chosen['period_end']and row['accn']==chosen['accession']and row['form']==chosen['form']and row['filed']==chosen['filed']
                    original={k:v for k,v in row.items()if k not in ['unit','tag']};assert original in gaap[tag]['units']['USD']
                    nonlocal fieldrows
                    fieldrows+=1;values.append(Decimal(str(row['val'])))
                assert values and len(set(values))==1 and values[0]==Decimal(r['value']);return values[0]
            a=value('Assets')
            if chosen['method']=='literal_combined':c=value('CashCashEquivalentsAndShortTermInvestments')
            else:c=value('CashAndCashEquivalentsAtCarryingValue')+value('ShortTermInvestments')
            assert a>0 and 0<=c<=a and c==Decimal(actual['cash_investments'])and a==Decimal(actual['assets'])
            method_counts[chosen['method']]=method_counts.get(chosen['method'],0)+1
            for symbol in [s+'.US'for s in data['symbols']if s+'.US'in cash]:
                assert cash.at[pd.Timestamp(day),symbol]==float(c)and assets.at[pd.Timestamp(day),symbol]==float(a)
    # Existing Registry owner applies safe_div then x-sectional zscore. This is
    # numerical reconciliation,not a new independently simulated factor/return.
    ratio=cash/(assets+1e-12)
    mean=ratio.mean(axis=1);std=ratio.std(axis=1,ddof=1)
    expected=ratio.sub(mean,axis=0).div(std.where(std>0),axis=0).where(baseline.notna())
    for day in raw.index:
        diff=(expected.loc[day]-raw.loc[day]).abs().dropna()
        if len(diff):maxratio=max(maxratio,float(diff.max()))
    assert raw.notna().equals(expected.notna())and maxratio<1e-10,maxratio
    labels=panel(p['inputs']['labels']['path']);prices=panel(HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv');cal=xcals.get_calendar('XNYS',start='2020-01-01',end='2027-12-31');labelcells=0
    for day in labels.index:
        month=day.to_period('M')+1;end=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]
        for symbol,v in labels.loc[day].dropna().items():
            assert abs(v-(prices.at[end,symbol]/prices.at[day,symbol]-1))<2e-15;labelcells+=1
    points=icrows=0;group_error=0.;stats=[]
    for receipt in read(out/'factor_receipts.json')if(out/'factor_receipts.json').exists()else[]:
        policy,split=receipt['policy'],receipt['split'];folder=out/'diagnostics'/policy/split;factor=pd.read_csv(folder/'factor.csv',index_col=0);target=pd.read_csv(folder/'returns.csv',index_col=0);curve=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0);running=np.ones(5);ics=[]
        for day in curve.index:
            pairs=pd.DataFrame(dict(f=factor.loc[day],r=target.loc[day])).dropna();ordered=pairs.sort_values('f',kind='stable');bins=np.searchsorted(np.linspace(1,len(ordered),6)[1:],np.arange(1,len(ordered)+1),side='left')
            for g in range(5):
                values=ordered.r.to_numpy()[bins==g];running[g]*=1+math.fsum(float(v)for v in values)/len(values);e=abs(running[g]-curve.at[day,f'Group_{g+1}']);assert e<1e-12;points+=1;group_error=max(group_error,e)
            ics.append(float(spearmanr(pairs.f,pairs.r).statistic));icrows+=1
        stats.append(dict(policy=policy,split=split,ic_mean=float(np.mean(ics)),ir=float(np.mean(ics)/np.std(ics,ddof=1)),ic_positive_ratio=float(np.mean(np.array(ics)>0))))
        actual=read(folder/'analysis/ic_summary.json')
        for key in ['ic_mean','ir','ic_positive_ratio']:assert abs(stats[-1][key]-actual[key])<.000051
    assert labelcells==20314
    save(HERE/'independent_verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),issuer_states_checked=states,available_states_checked=known,source_field_rows_checked=fieldrows,cash_methods=method_counts,existingratio_max_error=maxratio,price_only_label_cells=labelcells,IC_rows=icrows,group_NAV_points=points,maximum_group_NAV_error=group_error,stats=stats,no_independent_account_simulator=True,goal_complete=False))
    print('VERIFIED_QUARTER_CASH',states,known,fieldrows,points,flush=True)
if __name__=='__main__':main()
