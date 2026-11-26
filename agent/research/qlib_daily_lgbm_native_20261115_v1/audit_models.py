"""Daily clock, saved-tree, real replay and actual-native-statistics audit."""
import zlib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from run_models import HERE,ROOT,read,save,sha,panel
from src.quantlib.source_daily_lgbm import SourceDailyLGBM
from src.quantlib.source_xgboost import source_zscore_labels
from src.quantlib.session_factor_learning import session_model_scores
from src.quantlib.annual_forest import array_digest

def traverse(node,x,rows,out):
    if not len(rows):return
    if 'leaf_value'in node:out[rows]=float(node['leaf_value']);return
    assert node['decision_type']=='<='and node['missing_type']in ['None','NaN']
    value=x[rows,node['split_feature']].copy()
    if node['missing_type']=='None':value[np.isnan(value)]=0
    left=value<=float(node['threshold'])
    if node['missing_type']=='NaN':left[np.isnan(value)]=bool(node['default_left'])
    traverse(node['left_child'],x,rows[left],out);traverse(node['right_child'],x,rows[~left],out)

def main():
    import lightgbm as lgb
    source=HERE/'runtime/daily_inputs';out=HERE/'runtime/models';meta=read(source/'metadata.json');frozen=read(HERE/'prediction_freeze.json')
    for group in ['owners','daily_inputs']:
        for name,h in frozen[group].items():assert sha(name)==h,name
    assert read(HERE/'results.json')['status']=='predictive_rejection'
    index=pd.DatetimeIndex(meta['dates']);codes=pd.Index(meta['symbols']);names=meta['feature_names'];bank=np.load(source/'features.npy',mmap_mode='r')
    eligible=panel(source/'eligible.csv');labels=panel(source/'labels.csv');ends=pd.to_datetime(panel(source/'label_end.csv').iloc[:,0]);target=source_zscore_labels(labels,eligible)
    scores=panel(out/'scores.csv');records=read(out/'fit_records.json');parts=read(out/'native_fit_partitions.json');daily=read(out/'native_daily_records.json')
    assert len(records)==len(parts)==42 and len(daily)==len(scores)==877
    wrappers={};tree_count=0
    for row in records:
        assert sha(row['model_path'])==row['model_sha256'];model=lgb.Booster(model_str=zlib.decompress(open(row['model_path'],'rb').read()).decode())
        assert model.num_trees()==row['saved_trees'];wrapper=SourceDailyLGBM(names);wrapper.model=model;wrappers[row['decision']]=wrapper;tree_count+=model.num_trees()
    prediction_rows=0;max_error=0.;unique=[]
    for row in daily:
        day=pd.Timestamp(row['decision']);matrix=bank[index.get_loc(day)];known=eligible.loc[day].to_numpy()&np.isfinite(matrix).any(axis=1);live=matrix[known]
        assert array_digest(live)==row['live_x_sha256']and int(known.sum())==row['live_assets']
        assert scores.loc[day].notna().to_numpy().tolist()==known.tolist()
        wrapper=wrappers[row['model_decision']];expected=scores.loc[day,known].to_numpy()
        actual=wrapper.predict(live);np.testing.assert_allclose(actual,expected,atol=1e-12,rtol=1e-12)
        audit=np.zeros(len(live));dump=wrapper.model.dump_model();assert not dump['average_output']
        for tree in dump['tree_info']:
            contribution=np.empty(len(live));traverse(tree['tree_structure'],live,np.arange(len(live)),contribution);audit+=contribution
        max_error=max(max_error,float(np.max(np.abs(audit-expected))));np.testing.assert_allclose(audit,expected,atol=1e-12,rtol=1e-12)
        prediction_rows+=len(expected);unique.append(len(np.unique(expected)))
    # Independently reconstruct every admitted partition from calendar bounds,
    # known target ends and the frozen eligibility mask, then compare hashes.
    replay_inputs={};anchors=[records[0]['decision'],records[21]['decision'],records[-1]['decision']]
    for row,part in zip(records,parts):
        day=pd.Timestamp(row['decision']);lower=(day.to_period('M')-24).start_time;upper=day.to_period('M').start_time;valid_lower=(day.to_period('M')-6).start_time
        valid=index[(index>=valid_lower)&(index<upper)&ends.le(day).to_numpy()]
        train=index[(index>=lower)&(index<valid_lower)&ends.le(valid[0]).to_numpy()]
        assert str(train[0].date())==part['train_first']and str(train[-1].date())==part['train_last']
        assert str(valid[0].date())==part['valid_first']and str(valid[-1].date())==part['valid_last']
        arrays=[]
        for dates in [train,valid]:
            x=bank[index.get_indexer(dates)].reshape(-1,len(names));y=target.reindex(dates).to_numpy().ravel();mask=eligible.reindex(dates).to_numpy().ravel()&np.isfinite(y)&np.isfinite(x).any(axis=1);arrays.extend([x[mask],y[mask]])
        for key,a in zip(['train_x','train_y','valid_x','valid_y'],arrays):assert array_digest(a)==row[key+'_sha256']==part[key+'_sha256']
        if row['decision']in anchors:replay_inputs[row['decision']]=arrays
    replays=[]
    for day,arrays in replay_inputs.items():
        model=SourceDailyLGBM(names).fit(*arrays);primary=wrappers[day].model
        # Compare every forecast produced by this anchor model, not only the
        # first inference row. This is a real statistical refit, no new strategy.
        touched=0
        for row in daily:
            if row['model_decision']!=day:continue
            date=pd.Timestamp(row['decision']);matrix=bank[index.get_loc(date)];known=eligible.loc[date].to_numpy()&np.isfinite(matrix).any(axis=1)
            np.testing.assert_array_equal(model.predict(matrix[known]),wrappers[day].predict(matrix[known]));touched+=int(known.sum())
        replays.append(dict(decision=day,exact_predictions=True,forecast_cells=touched,**model.record))
    # Real future feature and still-unmatured label changes plus source-prefix
    # reruns through the actual native clock, using saved statistical models.
    clock_calls=0;clock_days=0
    by_day={r['decision']:r for r in records};refits=pd.DatetimeIndex([r['decision']for r in records])
    for cutoff in [pd.Timestamp(anchors[0]),pd.Timestamp(anchors[1])]:
        subset=scores.index[scores.index<=cutoff];refs=refits[refits<=cutoff];changed=np.array(bank,copy=True);changed[index>cutoff]*=-17;altered=labels.copy();altered.loc[ends>cutoff]*=-13
        for mode in ['future','prefix']:
            call=[0]
            def restore(x,y,v,z):
                nonlocal clock_calls
                stamp=str(refs[call[0]].date());call[0]+=1;clock_calls+=1
                for key,a in zip(['train_x','train_y','valid_x','valid_y'],[x,y,v,z]):assert array_digest(a)==by_day[stamp][key+'_sha256']
                return wrappers[stamp]
            if mode=='future':checked=session_model_scores(changed,index,codes,names,eligible,source_zscore_labels(altered,eligible),ends,restore,evaluation_dates=subset,refit_dates=refs)
            else:
                selection=index<=cutoff;short=altered.loc[:cutoff].copy();short.loc[ends.loc[:cutoff]>cutoff]=np.nan
                checked=session_model_scores(bank[selection],index[selection],codes,names,eligible.loc[:cutoff],source_zscore_labels(short,eligible.loc[:cutoff]),ends.loc[:cutoff],restore,evaluation_dates=subset,refit_dates=refs)
            pd.testing.assert_frame_equal(scores.loc[subset],checked['scores'],check_exact=True);clock_days+=len(subset)
        del changed
    checked_ic=nav_cells=0;max_nav_error=0.
    for split in ['all','first_half','second_half']:
        for name in ['model','same_mask_carried_baseline']:
            folder=out/'diagnostics'/split/name;x=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);y=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True);observed=panel(folder/'analysis/ic_series.csv').iloc[:,0];curve=panel(folder/'analysis/group_equity.csv');values=[];groups=[]
            for day in observed.index:
                good=x.loc[day].notna()&y.loc[day].notna();xx=x.loc[day,good].to_numpy();yy=y.loc[day,good].to_numpy();ic=float(spearmanr(xx,yy).statistic);assert abs(ic-observed.loc[day])<1e-12;values.append(ic);checked_ic+=1
                order=np.argsort(xx,kind='stable');rank=np.empty(len(xx),int);rank[order]=np.arange(1,len(xx)+1);cut=np.quantile(np.arange(1,len(xx)+1),np.linspace(0,1,6))[1:-1];bins=np.searchsorted(cut,rank,side='left');groups.append([float(np.mean(yy[bins==g]))for g in range(5)])
            expected=np.cumprod(1+np.asarray(groups),axis=0);np.testing.assert_allclose(curve.to_numpy(),expected,atol=1e-12,rtol=1e-12);max_nav_error=max(max_nav_error,float(np.max(np.abs(curve.to_numpy()-expected))));nav_cells+=expected.size
            s=read(folder/'analysis/ic_summary.json');mean=float(np.mean(values));sd=float(np.std(values,ddof=1));assert round(mean,6)==s['ic_mean']and round(sd,6)==s['ic_std']and round(mean/sd,4)==s['ir']
    save(HERE/'daily_models_verification.json',dict(status='verified_source_daily_predictive_rejection',primary_models=42,trees_traversed=tree_count,prediction_cells_independently_checked=prediction_rows,maximum_tree_prediction_error=max_error,independent_real_refits=3,replays=replays,native_clock_future_prefix_fit_calls=clock_calls,native_clock_future_prefix_prediction_days=clock_days,actual_future_inputs_and_unmatured_label_changes=True,minimum_distinct_forecast_values=min(unique),maximum_distinct_forecast_values=max(unique),days_with_fewer_than_five_distinct_forecasts=sum(n<5 for n in unique),native_groups_split_ties=True,IC_observations_checked=checked_ic,group_diagnostic_cells=nav_cells,maximum_group_curve_error=max_nav_error,actual_accounts=0,actual_benches=0,goal_complete=False,independent_OOS=False))
    print('NATIVE_DAILY_MODELS_VERIFIED',prediction_rows,'predictions',tree_count,'trees',flush=True)
if __name__=='__main__':main()
