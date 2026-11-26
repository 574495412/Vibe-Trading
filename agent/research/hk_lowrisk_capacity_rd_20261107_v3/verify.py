"""Reconcile native fills/targets/NAV/bench and observed-state attribution."""
from pathlib import Path
import json
import sqlite3
import sys
import argparse
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import HERE,ROOT,PRIOR,read,save,sha
from account_audit import audit_account


def diagnostics():
    sys.path.insert(0,str(ROOT/'agent'))
    from src.factors.registry import Registry
    from src.factors.horizon_research import market_states
    from prepare import compose
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json')
    for group in ['source_hashes','input_hashes','prior_inputs','prior_bridges']:
        for file,digest in prep[group].items():assert sha(file)==digest,file
    close=pd.read_csv(PRIOR/'inputs_v3/total_return.csv',index_col=0,parse_dates=True)
    cut=pd.Timestamp(p['split']);cohort=close[p['cohorts']['expanded50']];other=cohort.copy()
    other.loc[cut:]*=np.linspace(.4,1.9,len(other.columns))[None,:]
    benchmark=close['2800.HK'];changed_benchmark=benchmark.copy();changed_benchmark.loc[cut:]*=.4
    state=market_states(benchmark).state;alternate=market_states(changed_benchmark).state
    pd.testing.assert_series_equal(state.loc[state.index<cut],alternate.loc[alternate.index<cut])
    reg=Registry();a={n:reg.compute(n,{'close':cohort}) for n in p['factor_ids']};b={n:reg.compute(n,{'close':other}) for n in p['factor_ids']}
    for n in a:pd.testing.assert_frame_equal(a[n].loc[a[n].index<cut],b[n].loc[b[n].index<cut])
    for n,f in compose(a,state).items():pd.testing.assert_frame_equal(f.loc[f.index<cut],compose(b,alternate)[n].loc[f.index<cut])
    checks=0;receipts=read(HERE/'runtime/diagnostics/factor_receipts.json')
    for row in receipts:
        folder=HERE/'runtime/diagnostics'/str(row['horizon'])/f"offset_{row['offset']}"/row['slice']
        file=folder/(row['factor']+'.csv');labels=folder/'returns.csv'
        assert sha(file)==row['factor_sha256'] and sha(labels)==row['label_sha256']
        factor=pd.read_csv(file,index_col=0,parse_dates=True);ret=pd.read_csv(labels,index_col=0,parse_dates=True)
        assert factor.index.equals(ret.index) and factor.columns.equals(ret.columns) and factor.notna().equals(ret.notna())
        positions=close.index.get_indexer(factor.index);assert (np.diff(positions)>=row['horizon']).all()
        if row['result']['status']=='ok':
            ic=pd.read_csv(Path(row['result']['output_dir'])/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            assert len(ic)==row['result']['ic_count'] and abs(ic.mean()-row['result']['ic_mean'])<5.1e-7
            for ts in {ic.index[0],ic.index[-1]}:
                mask=factor.loc[ts].notna()&ret.loc[ts].notna()
                assert abs(spearmanr(factor.loc[ts,mask],ret.loc[ts,mask]).statistic-ic.loc[ts])<1e-9
                checks+=1
    save(HERE/'diagnostic_verification.json',{'requests':len(receipts),'independent_ic_checks':checks,
        'future_factor_and_state_prefix_verified':True,'nonoverlap_and_axes_verified':True,'independent_oos':False})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--diagnostics-only',action='store_true');parser.add_argument('--follow',action='store_true');args=parser.parse_args()
    diagnostics()
    if args.diagnostics_only:return
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');out=HERE/'runtime/accounts_v2'
    for file,digest in read(out/'manifest.json')['source_hashes'].items():assert sha(file)==digest,file
    if not args.follow:assert read(out/'completion.json')['attempts']==229
    close=pd.read_csv(PRIOR/'inputs_v3/total_return.csv',index_col=0,parse_dates=True)
    sessions=[str(d.date()) for d in close.index]
    protocol={'markets':{'HK':{'start':p['evaluation_start'],'end':p['end'],'top_k':p['top_k'],'budget':p['budget'],
                              'replay_split':p['split'],'sessions':sessions}}}
    state=pd.read_csv(HERE/'inputs/states.csv',index_col=0,parse_dates=True).iloc[:,0].shift(1)
    rows=[];attribution=[]
    with sqlite3.connect(out/'strategy_store.db') as db:
        db.row_factory=sqlite3.Row
        while True:
            try:cases=read(out/'accounts.json')
            except json.JSONDecodeError:
                time.sleep(.2);continue
            if len(rows)==len(cases):
                if (out/'completion.json').exists():break
                assert args.follow
                time.sleep(2);continue
            case=cases[len(rows)]
            result=audit_account(case,prep,protocol,db)
            if result['complete']:
                equity=pd.read_csv(Path(case['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True).equity
                path=np.r_[p['initial_cash_hkd'],equity.to_numpy()];returns=pd.Series(path[1:]/path[:-1]-1,index=equity.index)
                regimes=state.reindex(equity.index);assert regimes.notna().all()
                fee_day={};fills=[json.loads(l) for l in (Path(case['run_dir'])/'artifacts/fills.jsonl').read_text().splitlines()]
                for fill in fills:fee_day[fill['timestamp'][:10]]=fee_day.get(fill['timestamp'][:10],0)+fill['fee']
                logs=[]
                for segment in ['trend','range','risk']:
                    r=returns.loc[regimes.eq(segment)];log=float(np.log1p(r).sum());logs.append(log)
                    attribution.append({'key':case['key'],'group':case['group'],'horizon':case['horizon'],'policy':case['policy'],
                        'cost':case['cost'],'claim':case['claim'],'halt':case['halt'],'state':segment,'sessions':len(r),
                        'log_contribution':log,'conditional_growth':float(np.expm1(log)),
                        'fees':sum(fee_day.get(str(d.date()),0) for d in r.index),'independent_stage_portfolio':False})
                assert abs(sum(logs)-np.log(path[-1]/path[0]))<1e-9
            rows.append(result);save(out/'verification_partial.json',{'accounts':rows})
            print('VERIFIED',case['key'],result['complete'],result.get('failure_reason',''),flush=True)
        bench=db.execute('select count(*) from bench_history').fetchone()[0]
    assert read(out/'completion.json')['attempts']==229 and len(rows)==229
    for file,digest in read(out/'manifest.json')['source_hashes'].items():assert sha(file)==digest,file
    assert bench==sum(r['complete'] for r in rows)
    save(HERE/'stage_attribution.json',{'rows':attribution,'method':p['stage_attribution']})
    pd.DataFrame(attribution).to_csv(HERE/'stage_attribution.csv',index=False)
    save(HERE/'results.json',{'native_attempts':len(rows),'completed':bench,'unknown':len(rows)-bench,'actual_bench_rows':bench,
        'equity_rows':sum(r.get('equity_rows',0) for r in rows),'fills_checked':sum(r.get('fill_count',0) for r in rows),
        'target_cells_checked':sum(r.get('target_cells_checked',0) for r in rows),'accounts':rows,
        'independent_oos':False,'deployed':False,'orders_submitted':0})


if __name__=='__main__':main()
