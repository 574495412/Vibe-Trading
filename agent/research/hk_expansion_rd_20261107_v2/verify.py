"""Native artifact/SQLite audit plus future-perturbation checks."""
import json
import argparse
from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE, ROOT, read, save, sha
from account_audit import audit_account


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--diagnostics-only', action='store_true')
    args = parser.parse_args()
    p, prep = read(HERE / "protocol.json"), read(HERE / "prepared.json")
    for group in [prep["input_hashes"],prep["source_hashes"],prep["bridge_hashes"]]:
        for file,digest in group.items():assert sha(file)==digest,file
    sys.path.insert(0,str(ROOT / "agent"))
    from src.factors.registry import Registry
    from src.factors.horizon_research import forward_labels, market_states, decision_calendar
    from prepare import compose
    price = pd.read_csv(HERE / "inputs_v3/total_return.csv",index_col=0,parse_dates=True)
    events=read(HERE / "inputs_v3/events.json"); registry=Registry()
    state=market_states(price['2800.HK']).state
    changed_benchmark=price['2800.HK'].copy()
    changed_benchmark.loc[p['split']:] *= .5
    alternate_state=market_states(changed_benchmark).state
    pd.testing.assert_series_equal(state.loc[state.index<pd.Timestamp(p['split'])],alternate_state.loc[alternate_state.index<pd.Timestamp(p['split'])])
    for pool,symbols in p['cohorts'].items():
        close=price[symbols];changed=close.copy();cut=pd.Timestamp(p['split'])
        changed.loc[cut:] *= np.linspace(1.1,2.,len(symbols))[None,:]
        a={n:registry.compute(n,{'close':close}) for n in p['factor_ids']}
        b={n:registry.compute(n,{'close':changed}) for n in p['factor_ids']}
        for n in a:pd.testing.assert_frame_equal(a[n].loc[a[n].index<cut],b[n].loc[b[n].index<cut])
        common=close.notna()
        for f in a.values():common &= f.notna()
        a={n:f.where(common) for n,f in a.items()}; b={n:f.where(common) for n,f in b.items()}
        for h in p['horizons']:
            dates,_=decision_calendar(close.index,p['evaluation_start'],h)
            original,weights,_=compose(a,forward_labels(close,h,events),state,dates,h)
            alternate,w2,_=compose(b,forward_labels(changed,h,events),alternate_state,dates,h)
            prefix=dates[dates<cut]
            pd.testing.assert_frame_equal(weights.loc[prefix],w2.loc[prefix])
            for name in original:pd.testing.assert_frame_equal(original[name].loc[prefix],alternate[name].loc[prefix])
    records=read(HERE / 'runtime/diagnostics_v3/factor_receipts.json');ic_checks=0
    for row in records:
        folder=HERE / 'runtime/diagnostics_v3' / row['cohort'] / str(row['horizon']) / f"offset_{row['offset']}" / row['slice']
        factor=folder / (row['factor']+'.csv');ret=folder / 'returns.csv'
        assert sha(factor)==row['factor_sha256'] and sha(ret)==row['label_sha256']
        f=pd.read_csv(factor,index_col=0,parse_dates=True);r=pd.read_csv(ret,index_col=0,parse_dates=True)
        assert f.index.equals(r.index) and f.columns.equals(r.columns) and f.notna().equals(r.notna())
        positions=price.index.get_indexer(f.index);assert (np.diff(positions)>=row['horizon']).all()
        if row['result']['status']=='ok':
            ic=pd.read_csv(folder / 'artifacts/factor' / row['factor'] / 'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            assert len(ic)==row['result']['ic_count'] and abs(ic.mean()-row['result']['ic_mean'])<5.1e-7
            for day in {ic.index[0],ic.index[-1]}:
                mask=f.loc[day].notna() & r.loc[day].notna()
                assert abs(spearmanr(f.loc[day,mask],r.loc[day,mask]).statistic-ic.loc[day])<1e-9
                ic_checks+=1
    save(HERE / 'diagnostic_verification.json',{'native_requests':len(records),'independent_ic_samples':ic_checks,
        'all_axes_and_nonoverlap_verified':True,'future_price_and_label_prefix_verified':True,'independent_oos':False})
    if args.diagnostics_only:
        return
    out=HERE / 'runtime/accounts_v1';manifest=read(out / 'manifest.json')
    for file,digest in manifest['source_hashes'].items():assert sha(file)==digest,file
    assert read(out/'completion.json')['attempts']==124
    rows=read(out/'accounts.json');assert len(rows)==124
    protocol={'markets':{'HK':{'start':p['evaluation_start'],'end':p['end'],'top_k':p['top_k'],'budget':p['budget'],'replay_split':p['split']}}}
    results=[]
    with sqlite3.connect((out / 'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            checked=audit_account(row,prep,protocol,db);results.append(checked)
            save(out/'verification_partial.json',{'accounts':results})
            print('VERIFIED',row['key'],checked['complete'],checked.get('failure_reason',''),flush=True)
        count=db.execute('select count(*) from bench_history').fetchone()[0]
    assert count==sum(r['complete'] for r in results)
    save(HERE/'results.json',{'native_attempts':len(results),'completed':count,'unknown':len(results)-count,
        'actual_bench_rows':count,'equity_rows':sum(r.get('equity_rows',0) for r in results),
        'fills_checked':sum(r.get('fill_count',0) for r in results),'target_cells_checked':sum(r.get('target_cells_checked',0) for r in results),
        'accounts':results,'orders_submitted':0,'services_changed':0,'independent_oos':False})


if __name__=='__main__':main()
