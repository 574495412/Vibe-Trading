"""Complete the preselected middle causal anchor using closed score prefixes.

Does not wait for later models that cannot affect this prefix. Aggregates the
already verified first anchor, without rerunning an unchanged completed check.
"""
from datetime import datetime,timezone
import sys
import numpy as np
import pandas as pd
from freeze import HERE,read,save,sha
from audit_models import independent_inputs
from src.quantlib.annual_forest import array_digest
from src.quantlib.session_sequence_learning import sequence_model_scores,source_rank_labels
sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
import torch
from src.quantlib.source_gru import SourceGRU


def main():
    assert not(HERE/'causal_mid_anchor.json').exists() and not(HERE/'causal_verification.json').exists()
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    index,codes,names,bank,eligible,labels,ends,target=independent_inputs()
    out=HERE/'runtime/models';records=read(out/'fit_records.json');by_day={r['decision']:r for r in records}
    all_refits=pd.DatetimeIndex(read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')['evaluations'])
    cutoff=all_refits[21];assert cutoff==pd.Timestamp('2024-12-31') and str(cutoff.date()) in by_day
    dates=index[(index>='2023-03-31')&(index<=cutoff)];refs=all_refits[:22]
    # Read exactly an immutable old prefix. The currently running model may
    # append future CSV rows, which this reader never consumes or ranks.
    primary=pd.read_csv(out/'scores_progress.csv',index_col=0,parse_dates=True,float_precision='round_trip',nrows=len(dates))
    assert primary.index.equals(dates) and primary.columns.equals(codes)
    first=read(HERE/'causal_first_anchor.json');assert first['torch_threads']==2 and first['actual_native_fit_calls']==2
    owners=[HERE/'audit_mid_anchor.py',HERE/'audit_models.py',HERE/'audit_causality.py',
            HERE.parents[1]/'src/quantlib/session_sequence_learning.py',HERE.parents[1]/'src/quantlib/source_gru.py']
    # HERE.parents[1] is agent, kept explicit for source-owner provenance.
    save(HERE/'mid_anchor_audit_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_mid_anchor_replay=True,owners={str(p):sha(p) for p in owners},
        preselected_cutoff=str(cutoff.date()),first_anchor_reused_from_closed_result=True,
        first_anchor_result_sha256=sha(HERE/'causal_first_anchor.json'),
        closed_model_files={r['model_path']:r['model_sha256'] for r in records if pd.Timestamp(r['decision'])<=cutoff}))
    wrappers={};probes=[]
    changed=bank.copy();changed[index>cutoff]*=-17
    yy=labels.copy();yy.loc[ends>cutoff]*=-13
    for mode in ['future','prefix']:
        called=[]
        def fit(t,v,n):
            stamp=str(refs[len(called)].date());r=by_day[stamp]
            for key,a in dict(train_coordinates=t.coordinates,train_y=t.targets,valid_coordinates=v.coordinates,
                              valid_y=v.targets,normalizer_input=n).items():assert array_digest(a)==r[key+'_sha256']
            called.append(stamp)
            if stamp not in wrappers:
                assert sha(r['model_path'])==r['model_sha256']
                wrappers[stamp]=SourceGRU().load(r['model_path'])
            return wrappers[stamp]
        if mode=='future':
            checked=sequence_model_scores(changed,index,codes,names,eligible,source_rank_labels(yy,eligible),ends,fit,
                                          evaluation_dates=dates,refit_dates=refs)
        else:
            select=index<=cutoff;prefix=yy.loc[:cutoff].copy();prefix.loc[ends.loc[:cutoff]>cutoff]=np.nan
            checked=sequence_model_scores(bank[select],index[select],codes,names,eligible.loc[:cutoff],
                source_rank_labels(prefix,eligible.loc[:cutoff]),ends.loc[:cutoff],fit,evaluation_dates=dates,refit_dates=refs)
        pd.testing.assert_frame_equal(primary,checked['scores'],check_exact=True,check_names=False)
        probes.append(dict(cutoff=str(cutoff.date()),mode=mode,exact_fit_partitions=len(called),prediction_days=len(dates),
            actual_future_feature_slots_touched=int((index>cutoff).sum()*len(codes)*len(names)),
            actual_future_feature_cells_changed=int(np.isfinite(bank[index>cutoff]).sum()),
            actual_not_yet_mature_label_cells=int(labels.loc[ends>cutoff].notna().sum().sum())))
        print('NATIVE_SEQUENCE_MIDDLE_CAUSAL',mode,len(called),len(dates),flush=True)
    result=dict(status='verified',probes=probes,torch_threads=2,actual_native_fit_calls=44,
        actual_prediction_days=sum(r['prediction_days'] for r in probes),additional_real_refits=0,
        saved_models_used_only_after_exact_training_input_hash_checks=True,goal_complete=False)
    save(HERE/'causal_mid_anchor.json',result)
    combined=first['probes']+probes
    save(HERE/'causal_verification.json',dict(status='verified',probes=combined,torch_threads=2,
        actual_native_fit_calls=sum(r['exact_fit_partitions'] for r in combined),
        actual_prediction_days=sum(r['prediction_days'] for r in combined),additional_real_refits=0,
        saved_models_used_only_after_exact_training_input_hash_checks=True,first_anchor_no_extra_repetition=True,
        first_component=str(HERE/'causal_first_anchor.json'),first_component_sha256=sha(HERE/'causal_first_anchor.json'),
        middle_component=str(HERE/'causal_mid_anchor.json'),middle_component_sha256=sha(HERE/'causal_mid_anchor.json'),
        scope='Two preselected actualnative future/prefix anchors;not full42model/account verification',goal_complete=False))
    for path,h in read(HERE/'mid_anchor_audit_freeze.json')['owners'].items():assert sha(path)==h,path
    print('COMBINED_PRESELECTED_NATIVE_CAUSAL_ANCHORS_VERIFIED',sum(r['exact_fit_partitions'] for r in combined),flush=True)

if __name__=='__main__':main()
