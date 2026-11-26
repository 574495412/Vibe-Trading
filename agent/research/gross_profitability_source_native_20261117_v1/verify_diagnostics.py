"""Independent rank IC/group diagnostic readback and stable native SQL snapshot."""
from contextlib import closing
import sqlite3

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE,read,save,sha


def main():
    out=HERE/'runtime';screen=read(HERE/'screen_results.json')
    assert screen['actual_factor_analysis_calls']==6 and not screen['conditional_account_admission']
    ic_rows=0;group_cells=0;max_ic_error=0.;max_group_error=0.;summaries={}
    for receipt in read(out/'factor_receipts.json'):
        folder=out/'diagnostics'/receipt['policy']/receipt['split']
        # Native tool reads CSV with the default pandas precision contract.
        factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
        returns=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        native_ic=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
        native_group=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True)
        ratio=np.ones(5);expected_ics=[]
        for day in factor.index:
            valid=factor.loc[day].notna()&returns.loc[day].notna()
            x,y=factor.loc[day,valid],returns.loc[day,valid]
            expected=float(spearmanr(x,y).statistic);error=abs(expected-float(native_ic.loc[day]))
            assert error<1e-12;max_ic_error=max(max_ic_error,error);expected_ics.append(expected);ic_rows+=1
            values=list(x.to_numpy());order=sorted(range(len(x)),key=lambda i:(values[i],i))
            buckets=[[]for _ in range(5)];boundaries=np.linspace(0,len(x)-1,6)
            for rank,position in enumerate(order):
                bucket=int(np.searchsorted(boundaries[1:-1],rank,side='left'))
                buckets[bucket].append(float(y.iloc[position]))
            ratio*=1+np.array([np.mean(group)for group in buckets])
            error=float(np.max(np.abs(ratio-native_group.loc[day].to_numpy())))
            assert error<1e-12;max_group_error=max(max_group_error,error);group_cells+=5
        values=np.array(expected_ics);summary=read(folder/'analysis/ic_summary.json')
        assert abs(summary['ic_mean']-values.mean())<=.000000500001
        assert abs(summary['ir']-values.mean()/values.std(ddof=1))<=.0000500001
        expected_count=42 if receipt['split']=='all'else 21
        assert len(values)==summary['ic_count']==expected_count
        summaries[receipt['policy']+'_'+receipt['split']]=dict(rows=len(values),IC=float(values.mean()),IR=float(values.mean()/values.std(ddof=1)))
    assert ic_rows==168 and group_cells==840
    snapshot=HERE/'strategy_store_snapshot.sqlite';assert not snapshot.exists()
    with closing(sqlite3.connect(out/'sdm/strategy_store.db'))as source,closing(sqlite3.connect(snapshot))as target:
        source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        benches=db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]
        disabled=db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]
        assert benches==0 and disabled==1
    save(HERE/'independent_diagnostic_verification.json',dict(independent_scipy_IC_rows=ic_rows,
        diagnostic_group_index_cells=group_cells,maximum_IC_error=max_ic_error,
        maximum_diagnostic_group_error=max_group_error,summaries=summaries,
        snapshot=str(snapshot),snapshot_sha256=sha(snapshot),actual_benches=benches,
        isolated_factor_disabled=disabled,new_funded_accounts=0,
        calendar_cagr=None,max_drawdown=None,group_index_not_funded_account=True,goal_complete=False))
    print('DIAGNOSTICS_VERIFIED',ic_rows,'IC;',group_cells,'groupindexcells;0benches')


if __name__=='__main__':main()
