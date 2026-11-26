"""Audit unchanged-score native cash-contract replays and entire financial paths."""
from pathlib import Path
import importlib.util
import json
import os
import sqlite3
import sys
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    batch = HERE/'runtime/accounts_v1'; prep = read(HERE/'runtime/inputs_v1/prepared.json')
    protocol = read(HERE/'protocol.json'); manifest = read(batch/'batch_manifest.json')
    assert sha(HERE/'protocol.json') == prep['protocol_sha256']
    for path, digest in {**prep['source_and_input_hashes'], **manifest['source_hashes']}.items(): assert sha(path) == digest, path
    for path,digest in prep['markets']['US']['input_hashes'].items(): assert sha(path)==digest,path
    cases = read(batch/'accounts.json'); assert len(cases)==16 and all(r['status']=='ok' for r in cases)
    spec=importlib.util.spec_from_file_location('current_known_cash_audit',HERE/'audit_cash.py')
    audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
    rows=[]
    with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in cases:
            result=audit.audit_account(row,prep['markets']['US'],protocol,db);rows.append(result)
            print('AUDITED',row['key'],result['complete'],flush=True)
        assert db.execute('select count(*) from bench_history').fetchone()[0]==16
    source=HERE.parent/'intraday_momentum_native_20261111_v1'
    oldrows=read(source/'results.json')['accounts']+read(source/'ablation/results.json')['accounts']
    financial=['equity.csv','positions.csv','target_positions.csv','fills.jsonl','trades.csv','cash_account_journal.json']
    def compare(left,right):
        a,b=[Path(r['run_dir'])/'artifacts' for r in [left,right]]
        equity,reference=[pd.read_csv(p/'equity.csv',index_col=0,parse_dates=True) for p in [a,b]]
        assert equity.index.equals(reference.index)
        difference=float(np.abs(equity[['ret','equity','drawdown']].to_numpy()-reference[['ret','equity','drawdown']].to_numpy()).max())
        files=[{'name':name,'left_sha256':sha(a/name),'right_sha256':sha(b/name),'bytes_equal':sha(a/name)==sha(b/name)} for name in financial]
        assert difference<1e-8 and all(r['bytes_equal'] for r in files)
        return {'left':left['key'],'right':right['key'],'nav_max_difference':difference,'financial_files':files}
    default_parity=[];principal_parity=[];claim_checks=[]
    for row in rows:
        policy=row['policy'].split('_',1)[1]
        if row['policy'].startswith('legacy_'):
            previous=next(r for r in oldrows if r['market']=='US' and r['policy']==policy and r['cost']==row['cost'] and r['claim']==row['claim'])
            default_parity.append(compare(row,previous))
        else:
            gross=next(r for r in rows if r['policy']=='legacy_'+policy and r['cost']==row['cost'] and r['claim']=='gross')
            principal_parity.append(compare(row,gross))
            run=Path(row['run_dir']);art=run/'artifacts';known=read(art/'known_cash_merger_claims.json')
            receivables=read(art/'cash_receivables.json');journal=read(art/'cash_account_journal.json')
            cfg=read(run/'config.json')
            assert len({r['cash_entitlement_id'] for r in known})==len(known)
            for c in known:
                assert c['payment_date'] is None and not c['payment_verified'] and c['spendable_cash']==0 and c['interest_accrued']==0
                assert abs(c['principal_amount']-c['parent_quantity']*c['cash_per_share'])<1e-10
                matched=[r for r in receivables if r.get('cash_entitlement_id')==c['cash_entitlement_id']]
                assert len(matched)==1 and matched[0]['date'] is None and matched[0]['amount']==c['principal_amount']
                # Full daily account audit already proves no spendable principal;
                # retaining an explicitly undated receivable also proves no
                # terminal transformation into a paid receipt occurred.
            claim_checks.append({'key':row['key'],'claims':known,'terminal_principal_still_locked':True})
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==batch/'strategy_store.db'
    receipts=[]
    for row in cases:
        reason='Accounting-only revalidation; conditional CTLT publisher clock, unconfirmed payment, prior failed strategy not promoted'
        state=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes=reason))
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason))
        assert state['status']==disabled['status']=='ok';receipts.append({'key':row['key'],'state':state,'disabled':disabled})
    for f in read(batch/'factor_registration.json')['factors']:
        value=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Reused factor diagnostic, no new admission'))
        assert value['status']=='ok';receipts.append(value)
    save(batch/'evaluation_receipts.json',receipts)
    with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('select count(*) from artifacts').fetchone()[0]==19
        assert db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0]==0
    validation={'actual_sqlite_bench':16,'registered_artifacts':19,'enabled_artifacts':0,
        'equity_rows':sum(r['equity_rows'] for r in rows),'fills':sum(r['fill_count'] for r in rows),'target_cells':sum(r['target_cells_checked'] for r in rows),
        'maximum_nav_error':max(r['max_nav_error'] for r in rows),'maximum_cash_error':max(r['max_cash_error'] for r in rows)}
    save(HERE/'results.json',{'accounts':rows,'verification':validation,'default_off_parity':default_parity,
        'known_principal_matches_legacy_gross':principal_parity,'claim_checks':claim_checks,'source_review':read(HERE/'source_review.json'),
        'new_factor_analysis_calls':0,'same_signal_and_allocation':True,'independent_oos':False,'production_eligible':False,'broader_goal_complete':False,
        'orders_submitted':0,'services_changed':0,'audit_sources':{str(p):sha(p) for p in [Path(__file__),HERE/'audit_cash.py',HERE/'target_audit.py',HERE/'known_cash_contracts.json']}})
    print('VERIFIED16:8 legacy paths unchanged;8 known-principal paths match corresponding legacy gross; all19 registrations disabled',flush=True)


if __name__=='__main__':main()
