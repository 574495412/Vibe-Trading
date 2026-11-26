"""Independent source-forward, maturity, processor and native-FA reconciliation.

--available verifies only already closed model periods, without peeking at FA
or using a partial result to select models. Default requires the complete run.
"""
from pathlib import Path
import ast,json,sys
import numpy as np
import pandas as pd
from scipy.stats import rankdata,spearmanr
from freeze import HERE,read,save,sha
from src.quantlib.annual_forest import array_digest


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def independent_inputs():
    source=HERE.parent/'qlib_daily_lgbm_native_20261115_v1/runtime/daily_inputs';meta=read(source/'metadata.json')
    names=read(HERE/'protocol.json')['feature_names'];index=pd.DatetimeIndex(meta['dates']);codes=pd.Index(meta['symbols'])
    bank=np.array(np.load(source/'features.npy',mmap_mode='r')[:,:,[meta['feature_names'].index(n) for n in names]],order='C')
    eligible=panel(source/'eligible.csv');labels=panel(source/'labels.csv');ends=pd.to_datetime(panel(source/'label_end.csv').iloc[:,0])
    target=pd.DataFrame(np.nan,index=index,columns=codes)
    for day in index:
        mask=eligible.loc[day].to_numpy() & np.isfinite(labels.loc[day].to_numpy())
        if mask.any():target.loc[day,mask]=(rankdata(labels.loc[day,mask],method='average')/mask.sum()-.5)*3.46
    return index,codes,names,bank,eligible,labels,ends,target


def partition(day,index,bank,eligible,ends,target):
    upper=day.to_period('M').start_time;lower=(day.to_period('M')-24).start_time;vlower=(day.to_period('M')-6).start_time
    vd=index[(index>=vlower)&(index<upper)&ends.le(day).to_numpy()]
    td=index[(index>=lower)&(index<vlower)&ends.le(vd[0]).to_numpy()]
    packed=[]
    for dates in [td,vd]:
        pp=index.get_indexer(dates);x=bank[pp];yy=target.loc[dates].to_numpy()
        mask=eligible.loc[dates].to_numpy() & np.isfinite(x).any(axis=2);mask[pp<19,:]=False
        a,b=np.nonzero(mask & np.isfinite(yy));packed.append((np.column_stack([pp[a],b]),yy[a,b]))
        if dates is td:normalizer=x[mask]
    return td,vd,packed[0],packed[1],normalizer


def source_scope(torch):
    scope=dict(nn=torch.nn)
    tree=ast.parse((HERE/'references/pytorch_gru_ts.py').read_text())
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='GRUModel')
    exec(compile(ast.Module(body=[node],type_ignores=[]),'archived_source_GRUModel','exec'),scope)
    return scope['GRUModel']


def check_models(available=False):
    sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
    import torch
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    index,codes,names,bank,eligible,labels,ends,target=independent_inputs()
    out=HERE/'runtime/models';records=read(out/'fit_records.json');parts=read(out/'native_fit_partitions.json');daily=read(out/'native_daily_records.json')
    scores=panel(out/('scores_progress.csv' if available else'scores.csv'))
    if not available:assert len(records)==len(parts)==42 and len(scores)==len(daily)==877
    normalized=panel(out/'normalized_labels.csv');pd.testing.assert_frame_equal(target,normalized,check_exact=True,check_names=False)
    refits=pd.DatetimeIndex(read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')['evaluations'])
    net_class=source_scope(torch);verified=[];observations=0;values=0;max_error=0.;checked_parameters=0;unknown_context=0
    for r,part in zip(records,parts):
        stamp=r['decision'];day=pd.Timestamp(stamp);position=refits.get_loc(day)
        last=index[index<refits[position+1]][-1] if position+1<len(refits) else pd.Timestamp('2026-09-29')
        rows=[row for row in daily if row['model_decision']==stamp]
        if not rows or pd.Timestamp(rows[-1]['decision'])!=last:
            assert available;continue
        assert sha(r['model_path'])==r['model_sha256']
        td,vd,(tc,ty),(vc,vy),normalizer=partition(day,index,bank,eligible,ends,target)
        assert str(td[0].date())==part['train_first'] and str(td[-1].date())==part['train_last']
        assert str(vd[0].date())==part['valid_first'] and str(vd[-1].date())==part['valid_last']
        assert len(td)==part['training_sessions'] and len(vd)==part['validation_sessions']
        for key,a in dict(train_coordinates=tc,train_y=ty,valid_coordinates=vc,valid_y=vy,normalizer_x=normalizer).items():
            assert array_digest(a)==part[key+'_sha256']
        payload=torch.load(r['model_path'],map_location='cpu',weights_only=False)
        med=np.nanmedian(normalizer.astype(float),axis=0);scale=(np.nanmedian(abs(normalizer.astype(float)-med),axis=0)+1e-12)*1.4826
        np.testing.assert_array_equal(med,payload['median']);np.testing.assert_array_equal(scale,payload['scale'])
        assert med.tolist()==r['normalizer_median'] and scale.tolist()==r['normalizer_scale']
        network=net_class(d_feat=20,hidden_size=64,num_layers=2,dropout=0.);network.load_state_dict(payload['state']);network.eval()
        count=sum(a.numel() for a in payload['state'].values());assert count==r['parameter_count']==41537;checked_parameters+=count
        history=payload['history'];losses=np.array([e['valid_mse'] for e in history]);best=int(np.argmin(losses))
        assert best==r['best_epoch'] and losses[best]==r['best_valid_mse']
        assert len(history)==r['epochs_completed']<=200
        assert len(history)==200 or len(history)-1-best==10
        for e,row in enumerate(history):
            assert row['epoch']==e and row['best_epoch']==int(np.argmin(losses[:e+1]))
        def forward(coords):
            raw=bank[coords[:,0,None]+np.arange(-19,1),coords[:,1,None],:]
            processed=np.nan_to_num(np.clip((raw.astype(float)-med)/scale,-3,3),nan=0).astype('float32')
            with torch.no_grad():pred=network(torch.from_numpy(processed)).numpy().reshape(-1)
            return pred,raw
        valid_losses=[]
        with torch.no_grad():
            for start in range(0,len(vc)-len(vc)%800,800):
                pred,_=forward(vc[start:start+800])
                loss=((torch.from_numpy(pred)-torch.from_numpy(vy[start:start+800]))**2).mean()
                valid_losses.append(float(loss))
        assert abs(float(np.mean(valid_losses))-r['best_valid_mse'])<1e-12
        for row in rows:
            current=pd.Timestamp(row['decision']);pos=index.get_loc(current)
            mask=eligible.loc[current].to_numpy() & np.isfinite(bank[pos]).any(axis=1)
            cols=np.flatnonzero(mask);coords=np.column_stack([np.full(len(cols),pos),cols])
            assert str(index[pos-19].date())==row['first_context'] and row['last_context']==row['decision']
            assert array_digest(coords)==row['live_coordinates_sha256']
            assert scores.loc[current].notna().to_list()==mask.tolist()
            pred,raw=forward(coords);expected=scores.loc[current,mask].to_numpy()
            np.testing.assert_array_equal(pred.astype(float),expected)
            assert array_digest(pred.astype(float))==row['prediction_sha256']
            unknown_context+=int(np.isnan(raw).sum());values+=len(pred);observations+=1
            max_error=max(max_error,float(np.max(abs(expected-pred))))
        verified.append(dict(decision=stamp,prediction_days=len(rows),source_forward_exact=True,
            full_batch_validation_mse=float(np.mean(valid_losses)),parameter_values=count,
            normalizer_values_exact=40,train_rows=len(tc),valid_rows=len(vc),
            source_train_target_end=str(ends.iloc[tc[:,0]].max().date()),valid_first=str(vd[0].date())))
        print('INDEPENDENT_SEQUENCE_SOURCE_MODEL',stamp,len(rows),'days',flush=True)
    result=dict(status='partial_closed_period_audit' if available else'full_sequence_source_audit',primary_models_verified=len(verified),
        models=verified,prediction_days=observations,prediction_cells=values,maximum_prediction_error=max_error,
        parameter_values_checked=checked_parameters,raw_unknown_context_cells_retained=unknown_context,
        normalized_label_cells_verified=int(target.notna().sum().sum()),actual_accounts=0,actual_benches=0,
        artifact_decay_horizon_metadata_default=20,source_target_horizon_one_session=True,
        context_steps20_and_registered_decay_metadata_are_not_forward_holding_period=True,goal_complete=False)
    save(HERE/('available_models_audit.json' if available else'sequence_models_verification.json'),result)
    return result


def statistics():
    out=HERE/'runtime/models';ic_count=group_cells=0
    for split in ['all','first_half','second_half']:
        for name in ['model','same_mask_carried_baseline']:
            folder=out/'diagnostics'/split/name
            # The actual tool's ordinary CSV parser is part of its contract.
            x=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);y=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
            ic=panel(folder/'analysis/ic_series.csv').iloc[:,0];curves=panel(folder/'analysis/group_equity.csv');values=[];returns=[]
            for day in ic.index:
                mask=x.loc[day].notna() & y.loc[day].notna();a=x.loc[day,mask].to_numpy();b=y.loc[day,mask].to_numpy()
                value=float(spearmanr(a,b).statistic);assert abs(value-ic.loc[day])<1e-12;values.append(value);ic_count+=1
                order=np.argsort(a,kind='stable');ranks=np.empty(len(a),int);ranks[order]=np.arange(1,len(a)+1)
                edges=np.quantile(np.arange(1,len(a)+1),np.linspace(0,1,6))[1:-1];bins=np.searchsorted(edges,ranks,side='left')
                returns.append([float(b[bins==group].mean()) for group in range(5)])
            expected=np.cumprod(1+np.array(returns),axis=0);np.testing.assert_allclose(curves,expected,rtol=1e-12,atol=1e-12);group_cells+=expected.size
            s=read(folder/'analysis/ic_summary.json');mean=float(np.mean(values));sd=float(np.std(values,ddof=1))
            assert round(mean,6)==s['ic_mean'] and round(sd,6)==s['ic_std'] and round(mean/sd,4)==s['ir']
            assert round(float(np.mean(np.array(values)>0)),4)==s['ic_positive_ratio']
    save(HERE/'native_FA_verification.json',dict(status='actual_native_statistics_verified',IC_observations=ic_count,
        group_diagnostic_cells=group_cells,actual_FA_calls=6,group_indices_are_not_account_returns=True))


if __name__=='__main__':
    available='--available' in sys.argv
    check_models(available=available)
    if not available:statistics()
