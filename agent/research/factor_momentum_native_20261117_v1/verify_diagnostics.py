"""Independent SciPy ranks and scalar group payoffs for all163native FA."""
from contextlib import closing
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,read,save,sha


def main():
    out=HERE/'runtime';records=[];total_ic=group_cells=0;max_ic=max_group=0.;spreads={}
    receipts=read(out/'component_receipts.json')
    records.extend((out/'components'/r['feature'],r['feature'],True)for r in receipts)
    records.extend((out/'diagnostics'/r['policy']/r['split'],r['policy']+'_'+r['split'],False)for r in read(out/'factor_receipts.json'))
    assert len(records)==163
    for folder,name,component in records:
        # The actual native tool's CSV reader uses default float precision.
        factor=pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True)
        returns=pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        native_ic=pd.read_csv(folder/'analysis/ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
        native_group=pd.read_csv(folder/'analysis/group_equity.csv',index_col=0,parse_dates=True)
        ratio=np.ones(5);ics=[];dates=[];oneperiod=[]
        for day in factor.index:
            valid=factor.loc[day].notna()&returns.loc[day].notna()
            x,y=factor.loc[day,valid],returns.loc[day,valid]
            value=float(spearmanr(x,y).statistic)
            if np.isfinite(value):
                assert day in native_ic.index
                error=abs(value-float(native_ic.loc[day]));assert error<1e-12
                max_ic=max(max_ic,error);ics.append(value);dates.append(day);total_ic+=1
            else:assert day not in native_ic.index
            ordered=sorted(range(len(x)),key=lambda i:(float(x.iloc[i]),i))
            edges=np.percentile(np.arange(1,len(x)+1,dtype=float),np.linspace(0,1,6)*100)[1:-1]
            buckets=[[]for _ in range(5)]
            for rank,position in enumerate(ordered,1):buckets[int(np.searchsorted(edges,rank,side='left'))].append(float(y.iloc[position]))
            means=np.array([sum(b)/len(b)for b in buckets]);ratio*=1+means
            error=float(np.max(np.abs(ratio-native_group.loc[day].to_numpy())))
            assert error<1e-11,(folder,day,error)
            max_group=max(max_group,error);group_cells+=5;oneperiod.append(means[-1]-means[0])
        summary=read(folder/'analysis/ic_summary.json');values=np.array(ics)
        assert len(ics)==summary['ic_count']
        assert abs(summary['ic_mean']-values.mean())<=.000000500001
        assert abs(summary['ir']-values.mean()/values.std(ddof=1))<=.0000500001
        assert abs(summary['ic_positive_ratio']-float((values>0).mean()))<=.0000500001
        if component:spreads[name]=pd.Series(oneperiod,index=factor.index)
    native=pd.read_csv(out/'diagnostic_spreads.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    independent=pd.DataFrame(spreads,index=native.index).reindex(columns=native.columns)
    spread_error=float(np.max(np.abs(independent.to_numpy()-native.to_numpy())))
    assert spread_error<1e-12
    independent.to_csv(out/'independent_diagnostic_spreads.csv')
    assert total_ic==10724 and group_cells==53620
    snapshot=HERE/'strategy_store_snapshot.sqlite';assert not snapshot.exists()
    with closing(sqlite3.connect(out/'sdm/strategy_store.db'))as source,closing(sqlite3.connect(snapshot))as target:
        source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==1
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
    save(HERE/'independent_diagnostic_verification.json',dict(actual_native_FA=163,independent_scipy_IC_rows=total_ic,
        diagnostic_group_index_cells=group_cells,maximum_IC_error=max_ic,maximum_group_index_error=max_group,
        independent_component_spread_cells=independent.size,maximum_component_spread_error=spread_error,
        snapshot=str(snapshot),snapshot_sha256=sha(snapshot),actual_benches=0,isolated_record_disabled=1,
        funded_accounts=0,group_indices_are_not_funded_returns=True,goal_complete=False))
    print('DIAGNOSTICS_VERIFIED',total_ic,group_cells,spread_error,flush=True)


if __name__=='__main__':main()
