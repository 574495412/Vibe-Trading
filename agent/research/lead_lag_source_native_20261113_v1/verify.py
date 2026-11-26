"""Independent statistical/model custody checks;not a trading engine."""
from pathlib import Path
import warnings
import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist,squareform
from scipy.stats import spearmanr

from common import HERE,ROOT,read,save,sha
from run_models import panel,returns_input,frame_hash
from src.quantlib.lead_lag_clusters import LeadLagClusterModel


def main():
    protocol=read(HERE/'protocol.json');out=HERE/'runtime'
    assert read(out/'completion.json')['models']==21
    frozen=read(HERE/'implementation_freeze.json')
    assert all(sha(p)==h for p,h in frozen['hashes'].items())
    baseline=panel(ROOT/protocol['inputs']['baseline']);codes=baseline.columns
    price=panel(ROOT/protocol['inputs']['price']).reindex(columns=codes)
    blocked=panel(ROOT/protocol['inputs']['nonordinary']).reindex(columns=codes)
    returns=returns_input(price,blocked);daily=panel(out/'daily_signal.csv')
    eligible=baseline.reindex(baseline.index.union(daily.index)).sort_index().ffill().reindex(daily.index).notna()
    monthly=panel(out/'monthly_signal.csv');lineage=read(out/'model_lineage.json')
    packs=[np.load(row['file']) for row in lineage]
    predictions=pd.DataFrame(np.nan,index=daily.index,columns=codes)
    pointer=0;coef_checks=0;max_coef_error=0.;model_inputs=0
    for item,pack in zip(lineage,packs,strict=True):
        at=pd.Timestamp(item['date']);train=returns.loc[:at].tail(252)[item['symbols']]
        assert frame_hash(train)==item['input_sha256'];model_inputs+=1
        groups=pack['labels'];cluster=np.column_stack([train.iloc[:,groups==c].mean(axis=1).to_numpy() for c in range(10)])[-250:]
        # Explicit adjusted EWM recursion and scalar through-origin regression.
        smooth=np.empty_like(cluster);weighted=np.zeros(10);denominator=0.
        for t in range(len(cluster)):
            weighted=.6*weighted+cluster[t];denominator=.6*denominator+1.
            smooth[t]=weighted/denominator
        x=np.vstack([np.zeros(10),smooth[:-1]])
        for lead in range(10):
            for target in range(10):
                expected=float(sum(float(a)*float(b) for a,b in zip(x[:,lead],cluster[:,target],strict=True))/sum(float(a)**2 for a in x[:,lead]))
                error=abs(expected-pack['theta'][lead,target]);max_coef_error=max(max_coef_error,error)
                assert error<1e-12;coef_checks+=1
    weights=.6**np.arange(4,-1,-1);weights/=sum(weights)
    for day in daily.index:
        while pointer+1<len(lineage) and pd.Timestamp(lineage[pointer+1]['date'])<=day:pointer+=1
        item,pack=lineage[pointer],packs[pointer]
        recent=returns.loc[:day,item['symbols']].tail(5).to_numpy()
        smooth=np.full(10,np.nan)
        for c in range(10):
            values=recent[:,pack['labels']==c]
            if np.isfinite(values).all():
                average=np.array([sum(float(v) for v in row)/len(row) for row in values])
                smooth[c]=sum(float(a)*float(b) for a,b in zip(weights,average,strict=True))
        result=np.zeros(10)
        for target in range(10):
            leaders=np.flatnonzero(pack['edges'][:,target])
            if len(leaders):
                result[target]=(sum(float(pack['theta'][lead,target])*float(smooth[lead]) for lead in leaders)/10
                                if np.isfinite(smooth[leaders]).all() else np.nan)
        predictions.loc[day,item['symbols']]=np.sign(result[pack['labels']])
    predictions=predictions.where(eligible&price.reindex(daily.index).notna())
    pd.testing.assert_frame_equal(predictions,daily,check_exact=True,check_freq=False)
    future_checks=[];pair_checks=0;pair_max=0.
    for index in [0,10,20]:
        item,pack=lineage[index],packs[index];at=pd.Timestamp(item['date'])
        prefix=price.loc[:at];prefix_blocked=blocked.loc[:at]
        modified=price.copy();modified.loc[modified.index>at]*=31
        modified_events=blocked.copy();modified_events.loc[modified_events.index>at]=True
        observed=returns_input(modified,modified_events).loc[:at].tail(252)[item['symbols']]
        truncated=returns_input(prefix,prefix_blocked).tail(252)[item['symbols']]
        assert frame_hash(observed)==frame_hash(truncated)==item['input_sha256']
        print('VERIFY_REFIT',index,item['date'],flush=True)
        model=LeadLagClusterModel().fit(truncated)
        assert np.array_equal(model.labels,pack['labels']) and np.array_equal(model.edges,pack['edges'])
        assert np.allclose(model.theta,pack['theta'],atol=1e-12,rtol=1e-10)
        assert np.allclose(model.skew,pack['skew'],atol=1e-12,rtol=1e-12)
        future_checks.append(dict(model=index,asof=item['date'],real_future_perturbation=True,
                real_input_truncation=True,input_hash_exact=True,actual_independent_refit=True,
                labels_edges_exact=True,coefficients_close=True))
        array=truncated.to_numpy()
        def dcor(a,b):
            da=squareform(pdist(a[:,None],metric='euclidean'))
            db=squareform(pdist(b[:,None],metric='euclidean'))
            da=da-da.mean(0)-da.mean(1)[:,None]+da.mean()
            db=db-db.mean(0)-db.mean(1)[:,None]+db.mean()
            return np.sqrt(max(0.,np.mean(da*db))/np.sqrt(np.mean(da*da)*np.mean(db*db)))
        for left,right in [(0,1),(3,7),(15,31),(100,200)]:
            a=sum(dcor(array[:-lag,left],array[lag:,right]) for lag in range(1,6))
            b=sum(dcor(array[lag:,left],array[:-lag,right]) for lag in range(1,6))
            value=max(a,b)/(a+b)*np.sign(a-b)
            error=abs(value-pack['skew'][left,right]);pair_max=max(pair_max,error)
            assert error<1e-12;pair_checks+=1
    fa_checks=[];nav_cells=0;ic_rows=0;max_ic_error=0.;max_nav_error=0.
    for receipt in read(out/'factor_receipts.json'):
        folder=out/'diagnostics'/receipt['scale']/receipt['split']
        # Read exactly the CSV parser inputs consumed by native factor_analysis.
        f=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
        r=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        ic=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
        nav=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True)
        cumulative=np.ones(3);rows=[];dates=[]
        for day in f.index:
            shared=f.loc[day].notna()&r.loc[day].notna()
            x,y=f.loc[day,shared],r.loc[day,shared]
            if len(x)>=5 and x.nunique()>1 and y.nunique()>1:
                expected=float(spearmanr(x.to_numpy(),y.to_numpy()).statistic)
                error=abs(expected-ic.loc[day]);max_ic_error=max(max_ic_error,error);assert error<1e-12;ic_rows+=1
            means=[]
            for value in [-1,0,1]:
                members=y[x.eq(value)]
                if not len(members):break
                means.append(sum(float(v) for v in members)/len(members))
            if len(means)==3:
                cumulative*=1+np.array(means);rows.append(cumulative.copy());dates.append(day)
        assert list(nav.index)==dates
        if rows:
            error=float(np.max(np.abs(np.array(rows)-nav.to_numpy())));max_nav_error=max(max_nav_error,error)
            assert error<1e-12;nav_cells+=nav.size
        fa_checks.append(dict(scale=receipt['scale'],split=receipt['split'],ic_rows=len(ic),
                             complete_three_class_group_dates=len(nav),nav_cells=nav.size))
    candidates=read(HERE.parent/'us_inventory_change_native_20261113_v1/implementation_freeze.json')['peer_files']
    candidates+= [str(ROOT/protocol['inputs']['baseline'])]
    candidates += [str(HERE.parent/path) for path in ['us_inventory_change_native_20261113_v1/runtime/raw_inventory_change.csv',
                  'volume_trend_source_native_20261113_v1/runtime/raw_volume_trend.csv',
                  'qlib_xgboost_source_native_20261113_v1/runtime/models/scores.csv',
                  'qlib_ridge_wide_native_20261113_v1/runtime/models/scores.csv']]
    comparisons=[];skipped=[];peer_hashes={}
    def compare(name,value):
        matched=value.reindex(index=monthly.index,columns=monthly.columns)
        common=(monthly.notna()&matched.notna()).sum(axis=1)
        corr=monthly.corrwith(matched,axis=1,method='pearson').where(common>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30matched_stocks'));return
        comparisons.append(dict(peer=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    for filename in dict.fromkeys(candidates):
        path=Path(filename)
        if not path.exists():skipped.append(dict(peer=filename,reason='not_cached'));continue
        peer_hashes[filename]=sha(path)
        try:
            p=panel(path);p.index=pd.to_datetime(p.index)
            if not p.index.is_unique:raise ValueError('duplicate index')
            compare(filename,p.apply(pd.to_numeric,errors='coerce'))
        except (ValueError,TypeError):skipped.append(dict(peer=filename,reason='incompatible_cached_panel'))
    feature_root=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features'
    feature_frame=panel(feature_root/'baseline.csv');bundle=feature_root/'features.npz'
    peer_hashes[str(bundle)]=sha(bundle);peer_hashes[str(feature_root/'baseline.csv')]=sha(feature_root/'baseline.csv')
    with np.load(bundle) as features:
        for name in features.files:
            compare('cached_Alpha158_model_input:'+name,pd.DataFrame(features[name],index=feature_frame.index,columns=feature_frame.columns))
    comparisons.sort(key=lambda row:-row['mean_abs_pearson'])
    duplicate=any(x['mean_abs_pearson']>.99 for x in comparisons)
    save(out/'deduplication.json',dict(compared=comparisons,skipped=skipped,peer_hashes=peer_hashes,
         duplicate=duplicate,scope='Cached input/peer panels only,not all registered alphas',
         timing='After factor diagnostics,before any account;monthly gate already failed'))
    save(HERE/'independent_verification.json',dict(native_dataset_hash_checks=model_inputs,
        independent_OLS_coefficients=coef_checks,max_OLS_coefficient_error=max_coef_error,
        independent_signed_prediction_cells=int(predictions.size),all_signed_predictions_exact=True,
        actual_model_refits=3,future_checks=future_checks,distance_AUC_pairs=pair_checks,
        max_distance_AUC_pair_error=pair_max,actual_FA_checks=fa_checks,IC_rows_checked=ic_rows,
        max_IC_error=max_ic_error,literal_group_NAV_cells=nav_cells,max_group_NAV_error=max_nav_error,
        supported_cached_peers=len(comparisons),duplicate=duplicate,source_first_seen_certified=False,
        new_accounts=0,new_benches=0))
    assert all(sha(p)==h for p,h in frozen['hashes'].items())
    print('VERIFY_DONE',model_inputs,'models',coef_checks,'OLS cells',predictions.size,'prediction cells',
          '3refits',nav_cells,'groupNAV',len(comparisons),'supported peers',flush=True)


if __name__=='__main__':main()
