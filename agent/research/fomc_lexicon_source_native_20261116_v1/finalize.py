"""Terminal native lifecycle/readback and financial-output reconciliation."""
import ast
from contextlib import closing
from dataclasses import asdict
import os
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE,read,save,sha
from audit_cash import audit_account


def main():
    out=HERE/'runtime/accounts_v1';rows=read(out/'accounts.json')
    assert read(out/'completion.json')['tool_success']==len(rows)==4
    result=read(HERE/'results.json');assert not result['target_historical_candidate_found']
    (HERE/'hypotheses_before_rejection.json').write_bytes((out/'hypotheses.json').read_bytes())
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config,get_env_config
    reset_env_config()
    assert Path(get_env_config().paths.vibe_trading_strategy_store_db_path)==out/'strategy_store.db'
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    import json
    receipts=[]
    for row in rows:
        reply=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected'))
        assert reply['status']=='ok'and reply['hypothesis']['status']=='rejected'
        receipts.append(dict(tool='update_hypothesis',hypothesis_id=row['hypothesis_id'],result=reply))
    save(HERE/'hypothesis_rejection_receipts.json',receipts)
    snapshot=HERE/'strategy_store_snapshot.sqlite'
    assert not snapshot.exists()
    with closing(sqlite3.connect(out/'strategy_store.db'))as source,closing(sqlite3.connect(snapshot))as target:
        source.backup(target)
        target.execute('PRAGMA journal_mode=DELETE');target.commit()
    protocol=read(HERE/'protocol.json');prep=read(HERE/'runtime/inputs_recent/prepared.json')
    audit_protocol=dict(protocol,markets={'US':protocol['cohorts']['recent']})
    decisions=read(HERE/'independent_source_verification.json')['decisions']
    schedule=pd.read_csv(HERE/'runtime/inputs_recent/budget_schedule.csv',float_precision='round_trip')
    constants=0;audits=[]
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            run=Path(row['run_dir']);assert read(run/'state.json')['status']=='success'
            module=ast.parse((run/'code/signal_engine.py').read_text())
            values={n.targets[0].id:ast.literal_eval(n.value)for n in module.body if isinstance(n,ast.Assign)and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
            assert values['SCORE_FIELD']=='score_monthly_baseline'and values['TOP_K']==10 and values['N_DROP']==1
            for source,record in zip(decisions,schedule.to_dict('records'),strict=True):
                decision,budget=values['EXPOSURE_BY_EXECUTION'][record['execution']]
                expected=.5 if row['policy']=='tone_shift'and source['risk_high']else 1.
                assert decision==record['decision']==source['decision'] and budget==expected
                constants+=1
            audited=audit_account(row,prep['markets']['US'],audit_protocol,db)
            assert audited['complete']and audited['equity_rows']==877
            initial=db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            assert len(initial)==1 and initial[0]['bench_type']=='initial'
            artifact=db.execute('SELECT status,disabled_at FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()
            assert artifact['status']=='disabled'and artifact['disabled_at']
            audits.append(audited)
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    old=read(HERE.parent/'us_gpr_vintage_native_20261113_v1/results.json')['accounts']
    matches=[]
    for row in rows:
        if row['policy']!='full_control':continue
        earlier=next(a for a in old if a['policy']=='full_control'and a['cost']==row['cost'])
        files=[]
        for name in ['equity.csv','positions.csv','target_positions.csv']:
            current=Path(row['run_dir'])/'artifacts'/name
            previous=Path(earlier['run_dir'])/'artifacts'/name
            pd.testing.assert_frame_equal(pd.read_csv(current,index_col=0,float_precision='round_trip'),
                pd.read_csv(previous,index_col=0,float_precision='round_trip'),check_exact=True)
            files.append(dict(name=name,byte_exact=sha(current)==sha(previous)))
        matches.append(dict(cost=row['cost'],new_run=row['run_dir'],prior_run=earlier['run_dir'],financial_frames_exact=True,files=files))
    save(HERE/'final_verification.json',dict(complete_native_accounts=4,actual_initial_benches=4,
        isolated_artifacts_disabled=4,hypotheses_rejected=4,actual_native_exposure_constants_checked=constants,
        fresh_cash_nav_and_targets_audits=audits,full_control_prior_native_matches=matches,
        snapshot=str(snapshot),snapshot_sha256=sha(snapshot),goal_complete=False,production_eligible=False))
    print('VERIFIED4accounts/4benches;168exposures;2priorfullcontrols exact')


if __name__=='__main__':main()
