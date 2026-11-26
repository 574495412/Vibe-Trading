"""Record a nonnumeric axes fix and prove pre-account signal-file parity."""
from pathlib import Path
import pandas as pd
from common import HERE,read,save,sha
from learner import forecast


def main():
    assert not list((HERE/'runtime').glob('accounts_*')),'Amend before any new account outcomes'
    protocol=read(HERE/'protocol.json');archive=HERE/'runtime/learner_before_index_metadata.py.txt'
    assert sha(archive)==protocol['inputs']['learner']['sha256']
    folders=protocol['panel_directories'];frames={n:[] for n in ['momentum','acceleration','filing']}
    full=[];labels=[];ends=[]
    for cohort in ['early','later']:
        root=Path(folders[cohort+'_panels'])
        f=pd.read_csv(HERE/'runtime'/f'inputs_{cohort}/full.csv',index_col=0,parse_dates=True,float_precision='round_trip')
        y=pd.read_csv(root/'diagnostics/all/returns.csv',index_col=0,parse_dates=True,float_precision='round_trip')
        for name in frames:frames[name].append(pd.read_csv(root/('raw_'+name+'.csv'),index_col=0,parse_dates=True,float_precision='round_trip'))
        full.append(f);labels.append(y);ends.append(pd.Series(list(f.index[1:])+[pd.Timestamp(protocol['cohorts'][cohort]['end'])],index=f.index))
    f=pd.concat(full);y=pd.concat(labels);e=pd.concat(ends)
    result=forecast({k:pd.concat(v).reindex(index=f.index,columns=f.columns) for k,v in frames.items()},f,y,e)
    for key,file in [('scores','learned_scores.csv'),('weights','weights.csv')]:
        old=pd.read_csv(HERE/'runtime/model'/file,index_col=0,parse_dates=True,float_precision='round_trip')
        pd.testing.assert_frame_equal(result[key],old,check_exact=True,check_names=False)
    save(HERE/'implementation_amendment.json',dict(reason='Restore caller index/column metadata after native combination; regular-date tests exposed frequency-only mismatch',
        original_learner_archive=str(archive),original_learner_sha256=sha(archive),current_learner_sha256=sha(HERE/'learner.py'),
        frozen_protocol_unchanged=True,alpha_features_training_labels_and_rules_unchanged=True,
        all69month_scores_and_weights_exactly_equal_to_pre_fix=True,before_any_native_account=True))
    for cohort in ['early','later']:
        path=HERE/'runtime'/f'inputs_{cohort}/prepared.json'
        (path.parent/'prepared_before_index_metadata_fix.json').write_bytes(path.read_bytes())
        prep=read(path);deps=prep['source_and_input_hashes']
        deps[str(HERE/'learner.py')]=sha(HERE/'learner.py')
        deps[str(archive)]=sha(archive)
        deps[str(HERE/'implementation_amendment.json')]=sha(HERE/'implementation_amendment.json')
        deps[str(HERE/'prepare.py')]=sha(HERE/'prepare.py')
        deps[str(Path(__file__))]=sha(Path(__file__))
        save(path,prep)
    print('AMENDED metadata only;69 month score/weight panels exactly equal;no native account yet')


if __name__=='__main__':main()
