"""Native unaffected-path equality and end-date non-lookahead regression."""
from pathlib import Path
import pandas as pd
from common import HERE,PRIOR,read,save


def main():
    rows=read(HERE/'results.json')['accounts'];old={r['key']:r for r in read(PRIOR/'results.json')['accounts']}
    tests=[]
    for r in rows:
        if not r['complete'] or r['window']!='full' or r['offset']!=0 or r['halt']!='last':continue
        if (r['group'],r['policy'],r['horizon']) not in [('primary','blend',63),('control','benchmark',63)]:continue
        key=f"primary_expanded50_63_blend_{r['cost']}_{r['claim']}_halt_last" if r['policy']=='blend' else f"control_benchmark_21_benchmark_{r['cost']}_{r['claim']}_halt_last"
        a=old[key];first=Path(a['run_dir'])/'artifacts';second=Path(r['run_dir'])/'artifacts'
        x=pd.read_csv(first/'equity.csv',index_col=0);y=pd.read_csv(second/'equity.csv',index_col=0)
        pd.testing.assert_frame_equal(pd.read_csv(first/'target_positions.csv',index_col=0),pd.read_csv(second/'target_positions.csv',index_col=0))
        difference=float((x.equity-y.equity).abs().max());assert difference<1e-7 and r['pending_bonus_quantity']==0
        tests.append({'type':'unaffected_v3_path','key':r['key'],'prior_key':key,'max_nav_difference':difference,'targets_equal':True})
    assert len(tests)==8
    prefixes=0
    for a in rows:
        if a['window']!='train' or a['group']!='primary' or not a['complete']:continue
        b=next(r for r in rows if r['window']=='full' and r['group']=='primary' and all(r[n]==a[n] for n in ['horizon','offset','policy','cost','claim','halt','bonus_value']))
        if not b['complete']:continue
        x=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv',index_col=0).equity.iloc[:-1]
        y=pd.read_csv(Path(b['run_dir'])/'artifacts/equity.csv',index_col=0).equity.reindex(x.index)
        diff=float((x-y).abs().max());assert diff<1e-7,(a['key'],diff)
        prefixes+=1
    save(HERE/'native_regression.json',{'unaffected_paths':tests,'train_full_prefixes_checked':prefixes,
        'training_terminal_liquidation_excluded':True,'no_future_end_date_effect_before_terminal':True})


if __name__=='__main__':main()
