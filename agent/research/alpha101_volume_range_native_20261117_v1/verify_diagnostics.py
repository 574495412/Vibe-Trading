"""Independent48actualFA and closed native store readback; no account engine."""
from pathlib import Path
from contextlib import closing
import sqlite3
from math import fsum
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha,panel


def main():
    rows=points=0;max_ic=max_group=0.;stores=[];summaries=[];labels_count=0
    for name,screen_name in [('runtime','screen_results.json'),('runtime_exact_cov','screen_results_exact_cov.json')]:
        out=HERE/name;screen=read(HERE/screen_name)
        for entry in read(out/'factor_receipts.json'):
            folder=out/'diagnostics'/entry['factor']/entry['horizon']/entry['policy']/entry['split']
            factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True);target=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
            native_ic=panel(folder/'analysis/ic_series.csv').iloc[:,0];native_groups=panel(folder/'analysis/group_equity.csv')
            nav=np.ones(5);ics=[]
            for day in factor.index:
                known=factor.loc[day].notna()&target.loc[day].notna();x=factor.loc[day,known];y=target.loc[day,known]
                value=float(spearmanr(x,y).statistic)
                if np.isfinite(value):
                    error=abs(value-native_ic.at[day]);assert error<1e-12;max_ic=max(max_ic,error);rows+=1;ics.append(value)
                else:assert day not in native_ic.index
                order=sorted(range(len(x)),key=lambda i:(float(x.iloc[i]),i))
                edges=np.percentile(np.arange(1,len(x)+1),np.linspace(0,1,6)*100)[1:-1];groups=[[]for _ in range(5)]
                for rank,index in enumerate(order,1):groups[int(np.searchsorted(edges,rank,side='left'))].append(float(y.iloc[index]))
                nav*=1+np.array([fsum(group)/len(group)for group in groups])
                error=float(np.max(np.abs(nav-native_groups.loc[day].to_numpy())));assert error<1e-11
                max_group=max(max_group,error);points+=5
            values=np.array(ics);std=values.std(ddof=1)
            summary=dict(ic_mean=round(float(values.mean()),6),ic_std=round(float(std),6),ir=round(float(values.mean()/std),4),ic_positive_ratio=round(float((values>0).mean()),4),ic_count=len(values))
            assert summary==read(folder/'analysis/ic_summary.json')
            summaries.append(dict(runtime=name,factor=entry['factor'],horizon=entry['horizon'],policy=entry['policy'],split=entry['split'],summary=summary))
        snapshot=HERE/(name+'_strategy_store_snapshot.sqlite');assert not snapshot.exists()
        with closing(sqlite3.connect(out/'sdm/strategy_store.db'))as source,closing(sqlite3.connect(snapshot))as target:
            source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
        expected=3 if name=='runtime'else 1
        with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
            assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==expected
            assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==expected
            assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        stores.append(dict(snapshot=str(snapshot),sha256=sha(snapshot),disabled=expected,bench_rows=0))
    # Reconcile fixed-session labels independently at exact+5price positions.
    p=read(HERE/'protocol.json');prices=panel(p['inputs']['price']['path']);blocked=panel(p['inputs']['nonordinary']['path']).to_numpy(dtype=bool)
    actual=panel(HERE/'runtime/labels5.csv')
    for day in actual.index:
        i=prices.index.get_loc(day);values=prices.iloc[i:i+6].to_numpy()
        valid=(np.isfinite(values)&(values>0)).all(axis=0)&~blocked[i+1:i+6].any(axis=0)
        assert np.array_equal(actual.loc[day].notna().to_numpy(),valid)
        np.testing.assert_allclose(actual.loc[day,valid],values[-1,valid]/values[0,valid]-1,atol=1e-14,rtol=0)
        labels_count+=int(valid.sum())
    pd.testing.assert_frame_equal(actual,panel(HERE/'runtime_exact_cov/labels5.csv'),check_exact=True)
    assert len(summaries)==48 and rows==3472 and points==17360
    save(HERE/'independent_diagnostic_verification.json',dict(actual_FA_calls=48,independent_SciPy_IC_rows=rows,
        group_index_cells=points,maximum_IC_error=max_ic,maximum_group_index_error=max_group,
        verified_5session_labels=labels_count,corrected_label_matrix_exact=True,stores=stores,
        summaries=summaries,new_accounts=0,actual_benches=0,goal_complete=False))
    print('DIAGNOSTICS_VERIFIED',len(summaries),rows,points,labels_count,flush=True)


if __name__=='__main__':main()
