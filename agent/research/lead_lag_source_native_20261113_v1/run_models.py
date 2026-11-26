"""Native21rolling graph models and6actualFA calls;no account simulation."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import time

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE,ROOT,read,save,sha
from src.quantlib.lead_lag_clusters import LeadLagClusterModel
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def returns_input(price,blocked):
    known=price.where(np.isfinite(price)&price.gt(0))
    return np.log(known).diff().mask(blocked)


def frame_hash(frame):
    return hashlib.sha256(np.ascontiguousarray(frame.to_numpy(dtype=float)).tobytes()
            +'|'.join(map(str,frame.index)).encode()+'|'.join(frame.columns).encode()).hexdigest()


def main():
    protocol=read(HERE/'protocol.json');frozen=read(HERE/'implementation_freeze.json')
    for p,wanted in frozen['hashes'].items():assert sha(p)==wanted,p
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime';out.mkdir(exist_ok=False);(out/'models').mkdir()
    price=panel(ROOT/protocol['inputs']['price']);blocked=panel(ROOT/protocol['inputs']['nonordinary'])
    baseline=panel(ROOT/protocol['inputs']['baseline']);codes=baseline.columns
    price=price.reindex(columns=codes);blocked=blocked.reindex(columns=codes)
    assert len(codes)==495 and blocked.dtypes.eq(bool).all()
    cal=xcals.get_calendar('XNYS',start=price.index[0],end=price.index[-1])
    assert price.index.equals(cal.sessions_in_range(price.index[0],price.index[-1]))
    returns=returns_input(price,blocked)
    dates=baseline.index
    assert len(dates)==42 and dates[0]==pd.Timestamp('2023-03-31') and dates[-1]==pd.Timestamp('2026-08-31')
    daily=price.index[(price.index>=dates[0])&(price.index<pd.Timestamp('2026-09-30'))]
    assert len(daily)==877
    eligibility=baseline.reindex(baseline.index.union(daily)).sort_index().ffill().reindex(daily).notna()
    signal=pd.DataFrame(np.nan,index=daily,columns=codes)
    lineage=[];model=None;updates=set(dates[::2]);model_number=-1
    for day in daily:
        if day in updates:
            began=time.monotonic();model_number+=1
            train=returns.loc[:day].tail(252)
            selected=train.columns[np.isfinite(train).all()]
            train=train[selected]
            assert len(selected)>=100 and len(train)==252
            print('FIT_START',model_number,str(day.date()),len(selected),flush=True)
            model=LeadLagClusterModel().fit(train)
            label=f'{model_number:02d}_{day.date()}'
            np.savez_compressed(out/'models'/(label+'.npz'),skew=model.skew,
                labels=model.labels,eigenvalues=model.eigenvalues,flow=model.flow,edges=model.edges,
                theta=model.theta,training_cluster_returns=model.training_cluster_returns)
            meta=dict(number=model_number,date=str(day.date()),symbols=list(selected),input_sha256=frame_hash(train),
                      input_start=str(train.index[0].date()),input_end=str(train.index[-1].date()),
                      shape=list(train.shape),eigen_residual=model.eigen_residual,
                      cluster_sizes=np.bincount(model.labels,minlength=10).tolist(),
                      active_edges=int(model.edges.sum()),file=str(out/'models'/(label+'.npz')),
                      seconds=round(time.monotonic()-began,2))
            save(out/'models'/(label+'.json'),meta);lineage.append(meta)
            save(out/'model_lineage.json',lineage)
            print('FIT_DONE',model_number,meta['seconds'],'edges',meta['active_edges'],flush=True)
            if shutil.disk_usage(HERE).free<protocol['storage']['minimum_free_bytes']:
                raise RuntimeError('Bounded free-storage threshold;preserve partial models,do not restart')
        assert model is not None
        recent=returns.loc[:day,model.symbols].tail(5)
        prediction,_=model.predict(recent)
        signal.loc[day,model.symbols]=prediction
    assert len(lineage)==21
    registry=Registry()
    scored=registry.compute(protocol['factor_id'],dict(close=price.reindex(daily).where(eligibility),
                lead_lag_cluster_signal=signal.where(eligibility)))
    scored.to_csv(out/'daily_signal.csv');scored.reindex(dates).to_csv(out/'monthly_signal.csv')
    save(HERE/'registry_metadata.json',registry.get(protocol['factor_id']).meta)
    daily_labels=(price.shift(-1)/price-1).where(np.isfinite(price)&price.gt(0)&np.isfinite(price.shift(-1))
            &price.shift(-1).gt(0)&~blocked.shift(-1,fill_value=True)).reindex(daily).where(eligibility)
    daily_labels.to_csv(out/'daily_labels.csv')
    labels=panel(ROOT/protocol['inputs']['monthly_labels']).reindex(index=dates,columns=codes)
    scalar_labels=0
    for day in dates:
        end=price.index[(price.index.to_period('M')==day.to_period('M')+1)][-1]
        window=price.loc[day:end]
        valid=np.isfinite(window).all()&window.gt(0).all()&~blocked.loc[day:end].iloc[1:].any()&baseline.loc[day].notna()
        expected=(price.loc[end]/price.loc[day]-1).where(valid)
        pd.testing.assert_series_equal(labels.loc[day],expected,check_exact=False,atol=1e-12,rtol=1e-12,check_names=False)
        scalar_labels+=len(codes)
    labels.to_csv(out/'monthly_labels.csv')
    receipts=[];summaries={}
    for name,factor,target in [('daily',scored,daily_labels),('monthly',scored.reindex(dates),labels)]:
        axis=factor.index;half=len(axis)//2
        for part,subset in [('all',axis),('first_half',axis[:half]),('second_half',axis[half:])]:
            folder=out/'diagnostics'/name/part;folder.mkdir(parents=True)
            factor.loc[subset].to_csv(folder/'factor.csv');target.loc[subset].to_csv(folder/'returns.csv')
            response=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),
                return_csv=str(folder/'returns.csv'),output_dir=str(folder/'analysis'),n_groups=3,group_values=[-1,0,1]))
            receipts.append(dict(scale=name,split=part,result=response));save(out/'factor_receipts.json',receipts)
            if response.get('status')!='ok':raise RuntimeError(response)
            summaries[name+'_'+part]=read(folder/'analysis/ic_summary.json')
    monthly_gate=all(summaries['monthly_'+part]['ic_mean']>.03
        and summaries['monthly_'+part]['ir']>.5
        and summaries['monthly_'+part]['ic_positive_ratio']>.55
        and summaries['monthly_'+part]['ic_count']>=(24 if part=='all' else 12)
        for part in ['all','first_half','second_half'])
    save(HERE/'screen_results.json',dict(summaries=summaries,monthly_predictive_gate=monthly_gate,
        native_models=21,actual_factor_analysis_calls=6,independent_monthly_label_cells=scalar_labels,
        daily_finite_cells=int(scored.notna().sum().sum()),monthly_finite_cells=int(scored.reindex(dates).notna().sum().sum()),
        accounts=0,benches=0,goal_complete=False,independent_oos=False))
    assert all(sha(p)==wanted for p,wanted in frozen['hashes'].items()),'Input/owner drift during run'
    save(out/'completion.json',dict(models=21,decisions=877,factor_analysis_calls=6,source_drift=False))
    print('SCREEN_DONE',summaries,'monthly gate',monthly_gate,flush=True)


if __name__=='__main__':main()
