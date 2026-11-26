"""Independent diagnostics and audit of four isolated native account stores."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import time
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,ROOT,DATA,read,save,sha
from account_audit import audit_account
from experiment import grid


def diagnostics():
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json')
    for key in ['input_hashes','source_hashes','prior_inputs']:
        for f,digest in prep[key].items():assert sha(f)==digest,f
    sys.path.insert(0,str(ROOT/'agent'))
    from src.factors.registry import Registry
    from src.factors.horizon_research import market_states
    from prepare import compose
    close=pd.read_csv(DATA/'inputs_v3/total_return.csv',index_col=0,parse_dates=True);cut=pd.Timestamp(p['split'])
    before=close[p['cohorts']['expanded50']];after=before.copy();after.loc[cut:]*=np.linspace(.4,1.8,len(before.columns))[None,:]
    benchmark=close['2800.HK'];changed=benchmark.copy();changed.loc[cut:]*=.5
    state=market_states(benchmark).state;alternate=market_states(changed).state;reg=Registry()
    a={n:reg.compute(n,{'close':before}) for n in p['factor_ids']};b={n:reg.compute(n,{'close':after}) for n in p['factor_ids']}
    pd.testing.assert_series_equal(state.loc[state.index<cut],alternate.loc[alternate.index<cut])
    for n in a:pd.testing.assert_frame_equal(a[n].loc[a[n].index<cut],b[n].loc[b[n].index<cut])
    for n,f in compose(a,state).items():pd.testing.assert_frame_equal(f.loc[f.index<cut],compose(b,alternate)[n].loc[f.index<cut])
    checks=0;records=read(HERE/'runtime/diagnostics/factor_receipts.json')
    for row in records:
        folder=HERE/'runtime/diagnostics'/str(row['horizon'])/f"offset_{row['offset']}"/row['slice']
        file=folder/(row['factor']+'.csv');labels=folder/'returns.csv'
        assert sha(file)==row['factor_sha256'] and sha(labels)==row['label_sha256']
        f=pd.read_csv(file,index_col=0,parse_dates=True);r=pd.read_csv(labels,index_col=0,parse_dates=True)
        assert f.index.equals(r.index) and f.columns.equals(r.columns) and f.notna().equals(r.notna())
        pos=close.index.get_indexer(f.index);assert (np.diff(pos)>=row['horizon']).all()
        if row['result']['status']=='ok':
            ic=pd.read_csv(Path(row['result']['output_dir'])/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            assert len(ic)==row['result']['ic_count'] and abs(ic.mean()-row['result']['ic_mean'])<5.1e-7
            for day in {ic.index[0],ic.index[-1]}:
                mask=f.loc[day].notna()&r.loc[day].notna();assert abs(spearmanr(f.loc[day,mask],r.loc[day,mask]).statistic-ic.loc[day])<1e-9;checks+=1
    for window,period in p['windows'].items():
        index=close.index[close.index<=period['end']];first=int(index.searchsorted(pd.Timestamp(period['start'])))
        for h in period['horizons']:
            for offset in (0,h//2):
                cal=prep['calendars'][window][str(h)][str(offset)]
                expected=np.arange(first+offset,len(index)-1,h)
                assert cal['executions']==[str(d.date()) for d in index[expected]]
                assert cal['decisions']==[str(d.date()) for d in index[expected-1]]
    save(HERE/'diagnostic_verification.json',{'native_requests':len(records),'independent_ic_checks':checks,
        'axes_nonoverlap_entry_offsets_windows_verified':True,'future_price_state_prefix_verified':True,'independent_oos':False})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--follow',action='store_true');parser.add_argument('--diagnostics-only',action='store_true');args=parser.parse_args()
    diagnostics()
    if args.diagnostics_only:return
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');frozen=grid();checked={};failures={};done=set();attrs=[]
    stores=[]
    recovery=read(HERE/'recovery_plan.json')
    for i in range(p['shards']):
        stores.append({'name':f'shard_{i}','expected':len(recovery['completed_keys'][str(i)]),'interrupted':str(i) in {'0','1','3'}})
        if recovery['pending_keys'][str(i)]:stores.append({'name':f'recovery_shard_{i}','expected':len(recovery['pending_keys'][str(i)]),'interrupted':False})
    state=pd.read_csv(HERE/'inputs/states.csv',index_col=0,parse_dates=True).iloc[:,0].shift(1)
    while len(done)<len(stores):
        progressed=False
        for store_info in stores:
            out=HERE/'runtime'/store_info['name'];file=out/'accounts.json'
            if not file.exists():
                assert args.follow;continue
            manifest=read(out/'manifest.json')
            for f,digest in manifest['source_hashes'].items():assert sha(f)==digest,f
            cases=read(file)
            with sqlite3.connect(out/'strategy_store.db') as db:
                db.row_factory=sqlite3.Row
                for case in cases:
                    if case['key'] in checked:continue
                    assert case['key'] not in failures
                    result=audit_account(case,prep,p,db);checked[case['key']]=result;progressed=True
                    if result['complete']:
                        eq=pd.read_csv(Path(case['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).equity
                        path=np.r_[p['initial_cash_hkd'],eq.to_numpy()];returns=pd.Series(path[1:]/path[:-1]-1,index=eq.index)
                        tags=state.reindex(eq.index);assert tags.notna().all();logs=[]
                        fills=[json.loads(line) for line in (Path(case['run_dir'])/'artifacts/fills.jsonl').read_text().splitlines()]
                        fees={}
                        for fill in fills:fees[fill['timestamp'][:10]]=fees.get(fill['timestamp'][:10],0)+fill['fee']
                        for label in ['trend','range','risk']:
                            selected=returns.loc[tags.eq(label)];log=float(np.log1p(selected).sum());logs.append(log)
                            attrs.append({**{k:case[k] for k in ['key','group','window','horizon','offset','policy','cost','claim','halt','bonus_value']},
                                'state':label,'sessions':len(selected),'log_contribution':log,'conditional_growth':float(np.expm1(log)),
                                'mean_log_bps':log/len(selected)*10000 if len(selected) else None,'fees':sum(fees.get(str(d.date()),0) for d in selected.index),
                                'independent_stage_portfolio':False})
                        assert abs(sum(logs)-np.log(path[-1]/path[0]))<1e-9
                    print('VERIFIED',case['key'],result['complete'],result.get('pending_bonus_quantity'),result.get('failure_reason',''),flush=True)
                    save(HERE/'runtime/verification_partial.json',{'accounts':list(checked.values())})
                if store_info['interrupted'] or (out/'completion.json').exists():
                    if not store_info['interrupted']:
                        complete=read(out/'completion.json');assert complete['attempts']==complete['expected_attempts']==store_info['expected']
                    assert len(cases)==store_info['expected']
                    assert db.execute('select count(*) from bench_history').fetchone()[0]==sum(checked[c['key']]['complete'] for c in cases)
                    done.add(store_info['name'])
                elif (out/'storage_stop.json').exists():
                    raise RuntimeError('Native shard stopped for storage reserve; keep goal active and preserve all evidence')
                elif not args.follow:raise RuntimeError('Native shard incomplete')
        if len(done)<len(stores) and not progressed:time.sleep(2)
    assert len(checked)==len(frozen)==469
    rows=[checked[r['key']] for r in frozen]
    for row in rows:
        if row['group']=='strict_guard':assert not row['complete'] and 'UNSUPPORTED_HK_CORPORATE_ACTION:0003.HK' in row['failure_reason']
    pd.DataFrame(attrs).to_csv(HERE/'stage_attribution.csv',index=False);save(HERE/'stage_attribution.json',{'rows':attrs,'method':p['stage_attribution']})
    save(HERE/'results.json',{'native_attempts':len(rows),'stores':[r['name'] for r in stores],'excluded_enospc_orphans':len(recovery['orphan_attempts']),'native_execution_complete':sum(r['complete'] for r in rows),
        'native_failed':sum(not r['complete'] for r in rows),'actual_bench_rows':sum(r['complete'] for r in rows),
        'conditional_pending_bonus_cases':sum(r['complete'] and r['pending_bonus_quantity']>0 for r in rows),
        'equity_rows':sum(r.get('equity_rows',0) for r in rows),'fills_checked':sum(r.get('fill_count',0) for r in rows),
        'target_cells_checked':sum(r.get('target_cells_checked',0) for r in rows),'accounts':rows,
        'broker_delivery_confirmed':False,'independent_oos':False,'deployed':False,'orders_submitted':0})


if __name__=='__main__':main()
