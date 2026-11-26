"""Seal actual native stronger-benchmark accounts and compatible reference NAVs."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    out=HERE/'runtime/accounts_v1'
    prep=read(HERE/'runtime/inputs_v3/prepared.json')
    manifest=read(out/'batch_manifest.json')
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json') == prep['protocol_sha256']
    for p,s in {**prep['source_and_input_hashes'],**manifest['source_hashes'],**prep['markets']['US']['input_hashes']}.items():assert sha(p)==s,p
    rows=read(out/'accounts.json');audited=read(out/'per_account_audits.json')
    expected={(p,c,v) for p in protocol['markets']['US']['policies'] for c in protocol['costs'] for v in protocol['claim_scenarios']}
    assert len(rows)==len(audited)==len(expected)==12
    assert {(r['policy'],r['cost'],r['claim']) for r in rows}==expected
    old=read(HERE.parent/'conservative_native_20261106_v1/runtime/main_v1/accounts.json')
    parity=[];artifacts={}
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in audited:
            run=Path(row['run_dir']);assert row['complete'] and read(run/'state.json')['status']=='success'
            cfg=read(run/'config.json');provenance=read(run/'research_provenance.json')
            for name,key in [('config.json','config_sha256'),('data_bridge.yaml','bridge_sha256'),('code/signal_engine.py','signal_sha256')]:assert sha(run/name)==provenance[key]
            b=db.execute('select * from bench_history where artifact_id=?',(row['artifact_id'],)).fetchall()
            assert len(b)==1 and b[0]['run_dir']==str(run) and b[0]['bench_type']=='initial'
            for field,value in [('annual_return',row['native_annual_return']),('max_drawdown',row['max_drawdown']),('sharpe',row['sharpe'])]:assert abs(b[0][field]-value)<2e-6
            equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
            assert str(equity.index[0].date())=='2023-04-03' and str(equity.index[-1].date())=='2026-09-30' and cfg['initial_cash']==10000
            name='INCUMBENT' if row['policy']=='QUAL_MTUM' else row['policy']
            (previous,)=[r for r in old if r['name']==name and r['cost']==row['cost'] and r['claim']==row['claim'] and r['status']=='ok']
            previous_run=Path(previous['run_dir'])
            previous_eq=pd.read_csv(previous_run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip')
            assert equity.index.equals(previous_eq.index)
            error=float((equity[['ret','equity','drawdown']]-previous_eq[['ret','equity','drawdown']]).abs().max().max())
            assert error<1e-8,(row['key'],error)
            parity.append({'key':row['key'],'old_run_dir':str(previous_run),'maximum_account_error':error})
            artifacts[row['key']]={str(p):sha(p) for p in [run/'artifacts/equity.csv',run/'artifacts/fills.jsonl',run/'artifacts/target_positions.csv',run/'artifacts/cash_account_journal.json']}
    reference=read(HERE.parent/'acceleration_filing_revalidation_20261111_v1/results.json')
    comparisons=[]
    for row in audited:
        candidate=next(r for r in reference['accounts'] if r['policy']=='combined' and r['cost']==row['cost'] and r['claim']==row['claim'])
        comparisons.append({'policy':row['policy'],'cost':row['cost'],'claim':row['claim'],
            'candidate_cagr_increment':candidate['calendar_cagr']-row['calendar_cagr'],
            'candidate_drawdown_improvement':candidate['max_drawdown']-row['max_drawdown']})
    payload={'accounts':audited,'old_account_parity':parity,'comparisons':comparisons,'financial_artifact_hashes':artifacts,
        'verification':{'actual_sqlite_bench':True,'source_hashes':True,'native_account_audit':True,
            'equity_rows':sum(r['equity_rows'] for r in audited),'fills':sum(r['fill_count'] for r in audited),
            'target_cells':sum(r['target_cells_checked'] for r in audited),'maximum_nav_error':max(r['max_nav_error'] for r in audited),
            'maximum_cash_error':max(r['max_cash_error'] for r in audited)},'verifier_sha256':sha(Path(__file__)),
        'independent_oos':False,'broader_goal_complete':False,'orders_submitted':0,'services_changed':0}
    save(HERE/'results.json',payload);save(out/'verified_results.json',payload)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==out/'strategy_store.db'
    receipts=[]
    for row in rows:
        reason='Passive historical benchmark research only; no paper/live promotion'
        a=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason))
        b=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes=reason))
        assert a['status']==b['status']=='ok'
        receipts.append({'key':row['key'],'disabled':a,'hypothesis':b})
    save(out/'evaluation_receipts.json',receipts)
    print('VERIFIED',len(rows),'native ETF accounts; parity',len(parity),flush=True)


if __name__=='__main__':main()
