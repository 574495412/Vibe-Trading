"""Actual native future/prefix replay; saved models cannot hide bad fit inputs."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from freeze import HERE,read,save,sha
from audit_models import independent_inputs,panel
from src.quantlib.annual_forest import array_digest
from src.quantlib.session_sequence_learning import sequence_model_scores,source_rank_labels
sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
from src.quantlib.source_gru import SourceGRU
import torch


def main():
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    first_only='--first-only' in sys.argv
    index,codes,names,bank,eligible,labels,ends,target=independent_inputs()
    out=HERE/'runtime/models';records=read(out/'fit_records.json');by_day={r['decision']:r for r in records}
    primary=panel(out/('scores_progress.csv' if first_only else'scores.csv'))
    refits=pd.DatetimeIndex(read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')['evaluations'])
    anchors=refits[:1] if first_only else refits[[0,21]]
    wrappers={};probes=[]
    for cutoff in anchors:
        assert str(cutoff.date()) in by_day
        dates=primary.index[primary.index<=cutoff];refs=refits[refits<=cutoff]
        changed=bank.copy();changed[index>cutoff]*=-17
        yy=labels.copy();yy.loc[ends>cutoff]*=-13
        for mode in ['future','prefix']:
            called=[]
            def fit(t,v,n):
                stamp=str(refs[len(called)].date());r=by_day[stamp]
                for key,a in dict(train_coordinates=t.coordinates,train_y=t.targets,valid_coordinates=v.coordinates,
                                  valid_y=v.targets,normalizer_input=n).items():assert array_digest(a)==r[key+'_sha256']
                called.append(stamp)
                if stamp not in wrappers:wrappers[stamp]=SourceGRU().load(r['model_path'])
                return wrappers[stamp]
            if mode=='future':
                result=sequence_model_scores(changed,index,codes,names,eligible,source_rank_labels(yy,eligible),ends,fit,
                    evaluation_dates=dates,refit_dates=refs)
            else:
                select=index<=cutoff;prefix=yy.loc[:cutoff].copy();prefix.loc[ends.loc[:cutoff]>cutoff]=np.nan
                result=sequence_model_scores(bank[select],index[select],codes,names,eligible.loc[:cutoff],source_rank_labels(prefix,eligible.loc[:cutoff]),
                    ends.loc[:cutoff],fit,evaluation_dates=dates,refit_dates=refs)
            pd.testing.assert_frame_equal(primary.loc[dates],result['scores'],check_exact=True,check_names=False)
            probes.append(dict(cutoff=str(cutoff.date()),mode=mode,exact_fit_partitions=len(called),prediction_days=len(dates),
                actual_future_feature_slots_touched=int((index>cutoff).sum()*len(codes)*len(names)),
                actual_future_feature_cells_changed=int(np.isfinite(bank[index>cutoff]).sum()),
                actual_not_yet_mature_label_cells=int(labels.loc[ends>cutoff].notna().sum().sum())))
            print('NATIVE_SEQUENCE_CAUSAL_PREFIX',str(cutoff.date()),mode,len(called),len(dates),flush=True)
    save(HERE/('causal_first_anchor.json' if first_only else'causal_verification.json'),dict(status='verified',
        probes=probes,torch_threads=torch.get_num_threads(),actual_native_fit_calls=sum(p['exact_fit_partitions'] for p in probes),
        actual_prediction_days=sum(p['prediction_days'] for p in probes),additional_real_refits=0,
        saved_models_used_only_after_exact_training_input_hash_checks=True,goal_complete=False))

if __name__=='__main__':main()
