"""Paired native paths must agree when new constraints never bind."""
from pathlib import Path
import pandas as pd
from common import HERE, PRIOR, read, save


def main():
    old={r['key']:r for r in read(PRIOR/'results.json')['accounts']};checks=[]
    for row in read(HERE/'results.json')['accounts']:
        if (row['group'],row['horizon'],row['policy'],row['halt'],row['complete'])!=('primary',63,'blend','last',True):continue
        prior=old[f"expanded50_63_horizon_{row['cost']}_{row['claim']}"]
        a,b=Path(prior['run_dir'])/'artifacts',Path(row['run_dir'])/'artifacts'
        x=pd.read_csv(a/'equity.csv',index_col=0);y=pd.read_csv(b/'equity.csv',index_col=0)
        pd.testing.assert_frame_equal(pd.read_csv(a/'target_positions.csv',index_col=0),pd.read_csv(b/'target_positions.csv',index_col=0))
        difference=float((x.equity-y.equity).abs().max());assert difference<1e-7
        checks.append({'prior_key':prior['key'],'current_key':row['key'],'targets_equal':True,'maximum_native_nav_difference':difference})
    assert len(checks)==4
    save(HERE/'native_regression.json',{'description':'Paired native v2 horizon63 / v3 blend63 last-mark paths; unchanged economics when constraints never bind','pairs':checks})


if __name__=='__main__':main()
