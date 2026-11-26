"""Independent tree traversal, grouped metric and native FA reconciliation."""
import json,zlib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha
from prepare_train import load_inputs

def tree_prediction(doc,x):
    l=doc['learner'];assert l['objective']['name']=='rank:pairwise'
    m=l['gradient_booster']['model'];assert set(m['tree_info'])=={0}
    x=np.asarray(x,dtype=np.float32);total=np.full(len(x),float(l['learner_model_param']['base_score']),dtype=np.float32)
    for t in m['trees']:
        assert not any(t['split_type']);left=np.asarray(t['left_children']);right=np.asarray(t['right_children']);f=np.asarray(t['split_indices']);threshold=np.asarray(t['split_conditions'],dtype=np.float32);default=np.asarray(t['default_left'],dtype=bool)
        node=np.zeros(len(x),dtype=int)
        for _ in range(12):
            active=np.flatnonzero(left[node]>=0)
            if not len(active):break
            current=node[active];value=x[active,f[current]];go=np.where(np.isnan(value),default[current],value<threshold[current]);node[active]=np.where(go,left[current],right[current])
        assert(left[node]<0).all();total=np.asarray(total+threshold[node],dtype=np.float32)
    return total,len(m['trees'])

def ndcg(y,pred,groups):
    vals=[];start=0
    for n in groups:
        n=int(n);labels=y[start:start+n];p=pred[start:start+n];start+=n
        # Pinned CPU backend uses stable descending ArgSort on predictions.
        order=np.argsort(-p,kind='stable');gain=np.exp2(labels.astype(float))-1
        discount=1/np.log2(np.arange(n)+2)
        k=min(n,32)
        vals.append(float(np.dot(gain[order][:k],discount[:k])/np.dot(np.sort(gain)[::-1][:k],discount[:k])))
    return float(np.mean(vals))

def main():
    out=HERE/'runtime';fits=read(out/'fit_records.json');search=read(out/'search_record.json');assert len(fits)==50
    valid=np.load(out/'valid.npz');cells=0;err=0.;metricerr=0.
    for row in fits:
        path=HERE/'runtime/trials'/f"{row['trial']:02d}.model.json.z";assert sha(path)==row['model_sha256']
        doc=json.loads(zlib.decompress(path.read_bytes()));pred,trees=tree_prediction(doc,valid['x']);observed=np.load(out/'trials'/f"{row['trial']:02d}.valid.npz")['prediction']
        e=float(np.max(np.abs(pred-observed)));assert e<1e-6;(cells,err)=(cells+len(pred),max(err,e));assert trees==row['rounds']
        n=ndcg(valid['y'],observed,valid['groups']);d=abs(n-row['validation_ndcg']);assert d<1e-10,(row['trial'],n,row['validation_ndcg']);metricerr=max(metricerr,d)
    best=max(fits,key=lambda r:r['validation_ndcg']);assert best['trial']==search['selected_trial']
    features,baseline,labels,ends,dates,state=load_inputs();scores=pd.read_csv(out/'scores.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    doc=json.loads(zlib.decompress((out/'trials'/f"{best['trial']:02d}.model.json.z").read_bytes()));livecells=0
    for day in dates:
        known=scores.loc[day].notna().to_numpy();x=np.column_stack([f.loc[day].to_numpy()for f in features.values()])[known]
        pred,_=tree_prediction(doc,x);e=float(np.max(np.abs(pred-scores.loc[day].to_numpy()[known])));assert e<1e-6;err=max(err,e);livecells+=len(pred)
    # Real independent single selected fit, using the original declared arrays.
    import xgboost as xgb
    train=np.load(out/'train.npz');dtrain=xgb.DMatrix(train['x'],label=train['y'],feature_names=list(features));dtrain.set_group(train['groups'])
    replay=xgb.train(best['parameters'],dtrain,num_boost_round=best['rounds'],verbose_eval=False)
    dvalid=xgb.DMatrix(valid['x'],feature_names=list(features));p=replay.predict(dvalid);original=np.load(out/'trials'/f"{best['trial']:02d}.valid.npz")['prediction'];np.testing.assert_array_equal(p,original)
    for role in ['train','valid']:
        rows=read(out/(role+'_rows.json'))
        assert all(pd.Timestamp(r['mature_at'])<=dates[0]for r in rows)
        if role=='train':assert all(pd.Timestamp(r['mature_at'])<=pd.Timestamp(search['training_record']['valid_months'][0])for r in rows)
    points=iccount=0;maxgroup=0.;stats=[]
    for policy in ['ranker','masked']:
        for split in ['all','first_half','second_half']:
            folder=out/'diagnostics'/policy/split
            f=pd.read_csv(folder/'factor.csv',index_col=0);y=pd.read_csv(folder/'returns.csv',index_col=0);curve=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0);running=np.ones(5);ics=[]
            for day in curve.index:
                pairs=pd.DataFrame(dict(f=f.loc[day],r=y.loc[day])).dropna();ordered=pairs.sort_values('f',kind='stable');bins=np.searchsorted(np.linspace(1,len(ordered),6)[1:],np.arange(1,len(ordered)+1),side='left')
                for g in range(5):
                    v=ordered.r.to_numpy()[bins==g];running[g]*=1+sum(float(z)for z in v)/len(v);e=abs(running[g]-curve.at[day,f'Group_{g+1}']);assert e<1e-12;maxgroup=max(maxgroup,e);points+=1
                ics.append(float(spearmanr(pairs.f,pairs.r).statistic));iccount+=1
            actual=read(folder/'analysis/ic_summary.json');expected=dict(ic_mean=float(np.mean(ics)),ir=float(np.mean(ics)/np.std(ics,ddof=1)),ic_positive_ratio=float(np.mean(np.asarray(ics)>0)))
            for k,v in expected.items():assert abs(v-actual[k])<.000051,(policy,split,k,v,actual[k])
            stats.append(dict(policy=policy,split=split,independent=expected))
    result=dict(primary_search_models=50,selected_actual_refits=1,validation_prediction_cells_checked=cells,live_prediction_cells_checked=livecells,maximum_tree_prediction_error=err,grouped_NDCG_checks=50,maximum_NDCG_error=metricerr,earliest_best_trial_exact=True,independent_IC_rows=iccount,native_group_NAV_points=points,maximum_group_error=maxgroup,stats=stats,orders=0)
    save(HERE/'independent_model_verification.json',result);print('PAIRWISE_MODELS_AUDITED',cells,livecells,points,flush=True)
if __name__=='__main__':main()
