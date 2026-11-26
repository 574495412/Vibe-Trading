"""Audit separate native zero-mark replays of the nine prior halt failures."""
import sqlite3
import argparse
import pandas as pd
from common import HERE, PRIOR, read, save, sha
from account_audit import audit_account


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--audit-only',action='store_true');args=parser.parse_args()
    p=read(HERE/'protocol.json');prep=read(HERE/'prepared.json');out=HERE/'runtime/accounts_halt_stress'
    assert read(out/'completion.json')['attempts']==9
    for f,digest in read(out/'manifest.json')['source_hashes'].items():assert sha(f)==digest,f
    sessions=pd.read_csv(PRIOR/'inputs_v3/total_return.csv',index_col=0,parse_dates=True).index
    rules={'markets':{'HK':{'start':p['evaluation_start'],'end':p['end'],'top_k':5,'budget':.8,'replay_split':p['split'],
                           'sessions':[str(d.date()) for d in sessions]}}}
    with sqlite3.connect(out/'strategy_store.db') as db:
        db.row_factory=sqlite3.Row
        rows=[audit_account(r,prep,rules,db) for r in read(out/'accounts.json')]
        count=db.execute('select count(*) from bench_history').fetchone()[0]
    assert count==sum(r['complete'] for r in rows)
    save(HERE/'halt_stress_results.json',{'attempts':9,'completed':count,'unknown':9-count,'actual_bench_rows':count,
        'equity_rows':sum(r.get('equity_rows',0) for r in rows),'fills_checked':sum(r.get('fill_count',0) for r in rows),
        'accounts':rows,'deployed':False,'orders_submitted':0})
    if args.audit_only:return
    last={r['prior_key']:r for r in read(HERE/'results.json')['accounts'] if r['group']=='repair'}
    comparisons=[]
    for r in rows:
        matched=last[r['prior_key']]
        comparisons.append({'prior_key':r['prior_key'],'last_complete':matched['complete'],'zero_complete':r['complete'],
            'last_cagr':matched.get('calendar_cagr'),'zero_cagr':r.get('calendar_cagr'),
            'last_drawdown':matched.get('max_drawdown'),'zero_drawdown':r.get('max_drawdown'),
            'last_held_halt_sessions':matched.get('suspension_held_sessions'),'zero_held_halt_sessions':r.get('suspension_held_sessions'),
            'last_failure':matched.get('failure_reason'),'zero_failure':r.get('failure_reason')})
    pd.DataFrame(comparisons).to_csv(HERE/'halt_stress_comparison.csv',index=False)


if __name__=='__main__':main()
