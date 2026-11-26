"""Independent decimal source SD, raw-price labels and actual native diagnostics."""
from decimal import Decimal,localcontext
from datetime import datetime,timezone
from pathlib import Path
import math
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import exchange_calendars as xcals
from common import HERE,read,save,sha
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
    assert not(HERE/'independent_verification.json').exists()
    p=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json');out=HERE/'runtime'
    for group in ['owner_hashes','input_hashes']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    volume=panel(out/'monthly_volume.csv');sd=panel(out/'source_sd.csv');counts=panel(out/'source_counts.csv');raw=panel(out/'raw.csv');baseline=panel(p['inputs']['baseline']['path'])
    states=finite=0;error=0.;scaled=0.
    with localcontext()as ctx:
        ctx.prec=50
        for i,day in enumerate(volume.index):
            for symbol in volume.columns:
                values=[Decimal(str(v))for v in volume[symbol].iloc[max(0,i-35):i+1]if pd.notna(v)];n=len(values);states+=1
                assert counts.at[day,symbol]==n
                expected=None
                if n>=24:
                    mean=sum(values)/n;expected=float((sum((v-mean)**2 for v in values)/(n-1)).sqrt());finite+=1
                    e=abs(expected-sd.at[day,symbol]);error=max(error,e);scaled=max(scaled,e/max(1.,abs(expected)));assert e<=1e-6+abs(expected)*2e-14
                else:assert pd.isna(sd.at[day,symbol])
                if day in raw.index:
                    if expected is None or pd.isna(baseline.at[day,symbol]):assert pd.isna(raw.at[day,symbol])
                    else:assert math.isclose(raw.at[day,symbol],-expected,rel_tol=2e-14,abs_tol=1e-6)
    labels=panel(p['inputs']['labels']['path']);source=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    close=panel(source/'price.csv');events=panel(source/'nonordinary.csv').astype(bool)
    parent=read(HERE.parent/'dollar_volume_source_native_20261115_v1/protocol.json');masksource=parent['inputs']['labels'];assert sha(masksource['path'])==masksource['sha256']
    prior_mask=panel(masksource['path']).notna() # Availability only;never read old total-return target values.
    assert labels.notna().equals(prior_mask)
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31');labelcells=0;labelerror=0.
    for day in raw.index:
        m=day.to_period('M')+1;end=cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1];window=close.loc[day:end];future=window.index[1:]
        for symbol in raw.columns:
            values=window[symbol].to_numpy(dtype=float);good=bool(prior_mask.at[day,symbol])and np.isfinite(values).all()and(values>0).all()and not events.loc[future,symbol].any()
            if good:
                expected=values[-1]/values[0]-1;observed=labels.at[day,symbol];assert pd.notna(observed)
                e=abs(expected-observed);assert e<1e-14;labelerror=max(labelerror,e);labelcells+=1
            else:assert pd.isna(labels.at[day,symbol])
    points=icrows=0;grouperror=0.;summaries=[]
    receipts=read(out/'factor_receipts.json')
    for receipt in receipts:
        policy=receipt['policy'];split=receipt['split'];folder=out/'diagnostics'/policy/split
        # These are the actual default parser inputs used by FactorAnalysisTool.
        factor=pd.read_csv(folder/'factor.csv',index_col=0);target=pd.read_csv(folder/'returns.csv',index_col=0);curve=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0);running=np.ones(5);ics=[]
        for day in curve.index:
            pairs=pd.DataFrame(dict(f=factor.loc[day],r=target.loc[day])).dropna();ordered=pairs.sort_values('f',kind='stable');bins=np.searchsorted(np.linspace(1,len(ordered),6)[1:],np.arange(1,len(ordered)+1),side='left')
            for group in range(5):
                values=ordered.r.to_numpy()[bins==group];running[group]*=1+math.fsum(float(v)for v in values)/len(values)
                e=abs(running[group]-curve.at[day,f'Group_{group+1}']);assert e<1e-12;points+=1;grouperror=max(grouperror,e)
            ics.append(float(spearmanr(pairs.f,pairs.r).statistic));icrows+=1
        expected=dict(ic_mean=float(np.mean(ics)),ic_std=float(np.std(ics,ddof=1)),ir=float(np.mean(ics)/np.std(ics,ddof=1)),ic_positive_ratio=float(np.mean(np.array(ics)>0)))
        actual=read(folder/'analysis/ic_summary.json')
        for key,value in expected.items():assert abs(value-actual[key])<.000051,(policy,split,key)
        summaries.append(dict(policy=policy,split=split,expected=expected,reported=actual))
    assert len(receipts)==6 and points==840 and labelcells==20314
    save(HERE/'independent_verification.json',dict(checked_at=datetime.now(timezone.utc).isoformat(),monthly_source_states_checked=states,finite_SD_states_checked=finite,maximum_absolute_SD_error=error,maximum_relative_scaled_SD_error=scaled,independent_price_only_labels_checked=labelcells,maximum_label_error=labelerror,native_factor_analysis_calls_verified=len(receipts),native_IC_rows=icrows,native_group_NAV_points=points,maximum_group_NAV_error=grouperror,diagnostics=summaries,prior_availability_mask_preserved=True,old_total_return_values_not_used_as_outcomes=True,no_independent_account_simulator=True,goal_complete=False))
    print('VERIFIED_VOLSD',states,finite,labelcells,points,flush=True)
if __name__=='__main__':main()
