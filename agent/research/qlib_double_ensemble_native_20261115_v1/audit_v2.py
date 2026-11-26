"""Independent saved-tree and native-diagnostic audit; no NAV simulator."""
from pathlib import Path
import json,zlib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from run_models import HERE,ROOT,read,save,sha,panel

def tree_value(node,values,rows,out):
    if not len(rows):return
    if 'leaf_value'in node:out[rows]=float(node['leaf_value']);return
    assert node['decision_type']=='<='
    x=values[rows,node['split_feature']].copy();kind=node['missing_type']
    assert kind in ['NaN','None']
    if kind=='None':x[np.isnan(x)]=0
    left=x<=float(node['threshold'])
    if kind=='NaN':left[np.isnan(x)]=bool(node['default_left'])
    tree_value(node['left_child'],values,rows[left],out)
    tree_value(node['right_child'],values,rows[~left],out)

def main():
    p=read(HERE/'protocol.json');result=read(HERE/'results.json');out=HERE/'runtime/models'
    assert result['status']=='predictive_rejection'and not result['conditional_account_admission']
    for name,h in read(HERE/'implementation_freeze.json')['owner_and_peer_hashes'].items():assert sha(name)==h,name
    for name,h in p['inputs'].items():assert sha(name)==h,name
    for name,h in read(HERE/'dependency_preflight.json')['files'].items():assert sha(name)==h,name
    import lightgbm as lgb
    names=read(Path(p['features_path'])/'metadata.json')['feature_names'];records=read(out/'fit_records.json')
    assert len(records)==42
    trees=rows_checked=0;max_tree_error=max_saved_error=0.;weight_arrays=0
    for r in records:
        day=r['decision'];live=np.load(out/(day+'.live.npz'));values=live['values'];expected=live['prediction'];parts=[];independent=[]
        weights=np.load(out/(day+'.weights.npz'))
        for i,(file,meta,count)in enumerate(zip(r['model_paths'],r['submodels'],r['tree_counts'])):
            assert sha(file['path'])==file['sha256']
            text=zlib.decompress(Path(file['path']).read_bytes()).decode();model=lgb.Booster(model_str=text)
            assert model.num_trees()==count and model.feature_name()==meta['features']
            selected=values[:,[names.index(f)for f in meta['features']]]
            parts.append(model.predict(selected,num_threads=2))
            dump=model.dump_model();assert not dump['average_output']
            prediction=np.zeros(len(values))
            for tree in dump['tree_info']:
                contribution=np.empty(len(values));tree_value(tree['tree_structure'],selected,np.arange(len(values)),contribution);prediction+=contribution;trees+=1
            independent.append(prediction)
            w=weights[str(i)];assert np.isfinite(w).all()and(w>0).all()
            assert float(w.min())==meta['weights_min']and float(w.max())==meta['weights_max'];weight_arrays+=1
        actual=np.mean(parts,axis=0);audit=np.mean(independent,axis=0)
        max_saved_error=max(max_saved_error,float(np.max(np.abs(actual-expected))));max_tree_error=max(max_tree_error,float(np.max(np.abs(audit-expected))))
        np.testing.assert_allclose(actual,expected,atol=1e-12,rtol=1e-12);np.testing.assert_allclose(audit,expected,atol=1e-12,rtol=1e-12)
        rows_checked+=len(expected)
    source=Path(p['features_path']);labels=panel(source/'labels.csv');scores=panel(out/'scores.csv');base=panel(source/'baseline.csv').reindex(scores.index).where(scores.notna())
    checked_ic=group_cells=0;max_group_error=0.;parser_effects=[]
    for split,dates in [('all',scores.index),('first_half',scores.index[:21]),('second_half',scores.index[21:])]:
        for name,frame in [('model',scores),('same_mask_baseline',base)]:
            folder=out/'diagnostics'/split/name/'analysis';observed=panel(folder/'ic_series.csv').iloc[:,0];curve=panel(folder/'group_equity.csv');values=[]
            native_factor=pd.read_csv(folder.parent/'factor.csv',index_col=0,parse_dates=True);native_return=pd.read_csv(folder.parent/'returns.csv',index_col=0,parse_dates=True)
            exact=panel(folder.parent/'factor.csv');changed=((native_factor!=exact)&native_factor.notna()&exact.notna()).to_numpy().sum();parser_effects.append(dict(split=split,name=name,finite_cells_changed_by_native_default_parser=int(changed),maximum_distinct_value_count_reduction=max(int(exact.loc[d].nunique()-native_factor.loc[d].nunique())for d in dates)));group=[]
            for day in dates:
                x=native_factor.loc[day];y=native_return.loc[day];valid=x.notna()&y.notna();xx=x[valid].to_numpy();yy=y[valid].to_numpy()
                value=float(spearmanr(xx,yy).statistic);assert abs(value-observed.loc[day])<1e-12;values.append(value);checked_ic+=1
                order=np.argsort(xx,kind='stable');rank=np.empty(len(xx),dtype=int);rank[order]=np.arange(1,len(xx)+1)
                cuts=np.quantile(np.arange(1,len(xx)+1),np.linspace(0,1,6))[1:-1];bins=np.searchsorted(cuts,rank,side='left')
                group.append([float(np.mean(yy[bins==i]))for i in range(5)])
            expected=np.cumprod(1+np.asarray(group),axis=0);np.testing.assert_allclose(curve.to_numpy(),expected,atol=1e-12,rtol=1e-12)
            max_group_error=max(max_group_error,float(np.max(np.abs(curve.to_numpy()-expected))));group_cells+=expected.size
            summary=read(folder/'ic_summary.json');mean=float(np.mean(values));sd=float(np.std(values,ddof=1))
            assert round(mean,6)==summary['ic_mean']and round(sd,6)==summary['ic_std']and round(mean/sd,4)==summary['ir']
            assert round(float(np.mean(np.asarray(values)>0)),4)==summary['ic_positive_ratio']
    causal=read(out/'causal_verification.json');assert causal['native_fold_constructions']==130 and causal['additional_real_refits']==3
    partitions=read(out/'training_partitions.json');assert len(partitions)==42 and all(row['fitted']for row in partitions)
    for row in partitions:
        day=pd.Timestamp(row['decision']);assert pd.Timestamp(row['latest_training_label_end'])<=day and pd.Timestamp(row['latest_validation_label_end'])<=day
    save(HERE/'independent_verification.json',dict(status='verified_source_ensemble_predictive_rejection',native_default_csv_parser_effects=parser_effects,primary_models=42,primary_submodels=126,additional_audit_refits=3,saved_and_independent_tree_predictions=rows_checked,trees_traversed=trees,weight_arrays_checked=weight_arrays,maximum_saved_booster_prediction_error=max_saved_error,maximum_independent_tree_prediction_error=max_tree_error,IC_observations_checked=checked_ic,group_diagnostic_cells=group_cells,maximum_group_curve_error=max_group_error,native_maturity_folds=130,actual_factor_analysis_calls=6,actual_accounts=0,actual_benches=0,independent_OOS=False,goal_complete=False))
    print('DOUBLE_ENSEMBLE_AUDITED',rows_checked,'predictions',trees,'trees',flush=True)
if __name__=='__main__':main()
