"""Verify actual native state/benches and retire isolated research registrations."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from common import HERE,BASE,ROOT,read,save,sha

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args();out=BASE/'runtime'/args.batch
    manifest=read(out/'batch_manifest.json');prep_dir=Path(manifest['prepared']);prep=read(prep_dir/'prepared.json');assert sha(prep_dir/'prepared.json')==manifest['prepared_sha256']
    info=prep['markets']['US'];assert sha(info['base_config'])==info['base_config_sha256'] and sha(info['bridge'])==info['bridge_sha256']
    for p,h in {**prep['source_and_input_hashes'],**manifest['source_hashes'],**info['input_hashes']}.items():assert sha(p)==h,p
    for p,h in manifest['source_hashes'].items():assert sha(out/'owner_sources'/Path(p).relative_to(ROOT))==h
    old=read(BASE/'runtime/inputs_v1/prepared.json')['markets']['US'];assert info['calendars']==old['calendars'] and len(info['calendars']['monthly']['decisions'])==24
    for p,h in old['input_hashes'].items():assert info['input_hashes'][p]==h and sha(p)==h
    cfg=read(info['base_config']);original_cfg=read(old['base_config'])
    assert {k:v for k,v in cfg.items() if k not in {'codes','us_corporate_actions'}}=={k:v for k,v in original_cfg.items() if k not in {'codes','us_corporate_actions'}}
    assert set(cfg['codes'])-set(original_cfg['codes']) in [set(),{'VSCO.US'}]
    if 'VSCO.US' in cfg['codes']:
        import pandas as pd
        path=next(p for p in info['input_hashes'] if p.endswith('/VSCO.US.csv'));d=pd.read_csv(path,index_col=0);assert list(d.index)==['2021-08-03','2021-08-04'];assert d.filter(like='score_').isna().all().all()
    protocol=read(out/'protocol.json');rows=read(out/'accounts.json');completion=read(out/'completion.json');assert completion['attempts']==len(rows)
    costs=manifest.get('selected_costs',list(protocol['costs']));claims=manifest.get('selected_claims',list(protocol['claim_scenarios']));policies=manifest.get('selected_policies',protocol['markets']['US']['policies']);expected={(p,c,v) for p in policies for c in costs for v in claims};assert {(r['policy'],r['cost'],r['claim']) for r in rows}==expected and len(rows)==len(expected)
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'));sys.path.append(str(BASE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from audit_cash import audit_account
    audits=[];failures=[];statuses=[]
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            p=deepcopy(protocol);p['markets']['US'].update(protocol.get('policy_overrides',{}).get(row['policy'],{}));audit=audit_account(row,info,p,db)
            if row['status']=='ok':audits.append(audit)
            else:
                receipt=read(Path(row['run_dir'])/'backtest_tool_receipt.json');text=receipt.get('stderr','')+receipt.get('stdout','');matches=re.findall(r'UNRESOLVED_MATERIAL_ACTION:([^\s]+)',text);audit['unresolved_material_action']=matches[-1] if matches else None;failures.append(audit)
            assert db.execute('SELECT status FROM artifacts WHERE id=?',[row['artifact_id']]).fetchone()['status']=='disabled'
            r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='exploring',invalidation_notes='Frozen retrospective source repair. Preserve every failed attempt; successful historical account is not independent OOS, factor validity or deployment approval.'));assert r['status']=='ok';statuses.append(r)
        for factor in read(out/'factor_registration.json')['factors']:
            r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=factor['artifact_id'],reason='Frozen historical source diagnostic; no factor promotion or paper/live authorization'));assert r['status']=='ok';statuses.append(r)
        bench_count=db.execute('SELECT count(*) FROM bench_history').fetchone()[0];assert bench_count==len(audits)==completion['tool_success'];assert db.execute("SELECT count(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        result=dict(batch=args.batch,attempts=len(rows),completed_accounts=audits,failed_accounts=failures,actual_benches=bench_count,disabled_artifacts=db.execute('SELECT count(*) FROM artifacts').fetchone()[0],original_496_inputs_unchanged=True,selection_universe_unchanged=True,full_matrix=len(rows)==16,all_accounts_complete=len(audits)==len(rows),independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0)
    save(out/'retirement_receipts.json',statuses);save(out/'verified_followup.json',result);print('VERIFIED',args.batch,'complete',len(audits),'failed',len(failures),'benches',bench_count,flush=True)

if __name__=='__main__':main()
