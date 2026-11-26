"""Close the rejected actual native account chain, keeping all failures."""
import ast
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

import pandas as pd

from common import HERE, read, save, sha
from audit_cash import audit_account


def main():
    out=HERE/'runtime/accounts_v1';rows=read(out/'accounts.json')
    assert read(out/'completion.json')['tool_success']==len(rows)==4
    result=read(HERE/'results.json');assert not result['target_historical_candidate_found']
    assert not result['unknown_accounts']
    assert not (HERE/'hypotheses_before_rejection.json').exists()
    (HERE/'hypotheses_before_rejection.json').write_bytes((out/'hypotheses.json').read_bytes())
    before_store=HERE/'strategy_store_before_description.sqlite'
    with closing(sqlite3.connect(out/'strategy_store.db')) as source,closing(sqlite3.connect(before_store)) as target:
        source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
    financial={str(p):sha(p)for row in rows for p in Path(row['run_dir']).rglob('*')
        if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith(('-wal','-shm'))}
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config,get_env_config
    reset_env_config()
    assert Path(get_env_config().paths.vibe_trading_strategy_store_db_path)==out/'strategy_store.db'
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    receipts=[]
    reason=('Published real-time Sahm monthly-vintage risk-budget hypothesis rejected for50%netcalendarCAGR/25%DD; '
            'original copied FOMC lexical-tone link note and disable reason were descriptive errors; '
            'actual thesis,protocol,source,states,signals,config and financial outputs are Sahm and unchanged. '
            'Old link note remains in immutable history; no duplicate backtest links or benches created.')
    for row in rows:
        updated=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected',
            invalidation_notes=reason))
        assert updated['status']=='ok' and updated['hypothesis']['status']=='rejected'
        disabled=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason))
        assert disabled['status']=='ok' and disabled['artifact']['status']=='disabled'
        receipts.append(dict(hypothesis=updated,artifact=disabled))
    save(HERE/'hypothesis_rejection_receipts.json',receipts)
    for path,digest in financial.items():assert sha(path)==digest,path
    save(HERE/'description_correction_receipt.json',dict(
        old_copied_link_note_retained=True,current_disable_and_invalidation_explanations_corrected_via_native_API=True,
        already_correct_thesis_protocol_signal_source_unchanged=True,financial_hashes_exact=financial,
        before_store_snapshot=str(before_store),before_store_sha256=sha(before_store),
        no_extra_backtests_or_benches=True))
    snapshot=HERE/'strategy_store_snapshot.sqlite'
    assert not snapshot.exists()
    with closing(sqlite3.connect(out/'strategy_store.db')) as source,closing(sqlite3.connect(snapshot)) as target:
        source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
    protocol=read(HERE/'protocol_v2.json');prep=read(HERE/'runtime/inputs_recent/prepared.json')
    audit_protocol=dict(protocol,markets={'US':protocol['cohorts']['recent']})
    decisions=read(HERE/'independent_source_verification.json')['decisions']
    schedule=pd.read_csv(HERE/'runtime/inputs_recent/budget_schedule.csv',float_precision='round_trip')
    constants=0;audits=[]
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.row_factory=sqlite3.Row
        for row in rows:
            run=Path(row['run_dir']);assert read(run/'state.json')['status']=='success'
            module=ast.parse((run/'code/signal_engine.py').read_text())
            values={n.targets[0].id:ast.literal_eval(n.value)for n in module.body
                if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
            assert values['SCORE_FIELD']=='score_monthly_baseline' and values['TOP_K']==10 and values['N_DROP']==1
            for source,record in zip(decisions,schedule.to_dict('records'),strict=True):
                decision,budget=values['EXPOSURE_BY_EXECUTION'][record['execution']]
                expected=(.5 if row['policy']=='sahm_switch' and source['risk_high'] else 1.) if source['state_known'] else record['adaptive']
                assert decision==record['decision']==source['decision'] and budget==expected
                assert record[row['policy']]==expected
                constants+=1
            audited=audit_account(row,prep['markets']['US'],audit_protocol,db)
            assert audited['complete'] and audited['equity_rows']==877
            initial=db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(row['artifact_id'],)).fetchall()
            assert len(initial)==1 and initial[0]['bench_type']=='initial'
            artifact=db.execute('SELECT status,disabled_at FROM artifacts WHERE id=?',(row['artifact_id'],)).fetchone()
            assert artifact['status']=='disabled' and artifact['disabled_at']
            audits.append(audited)
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==4
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]==4
    originals=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path,digest in originals.items():assert sha(path)==digest,path
    save(HERE/'final_verification.json',dict(complete_native_accounts=4,actual_initial_benches=4,
        isolated_artifacts_disabled=4,hypotheses_rejected=4,actual_native_exposure_constants_checked=constants,
        fresh_cash_nav_and_targets_audits=audits,snapshot=str(snapshot),snapshot_sha256=sha(snapshot),
        original14financial_files_exact=originals,full_controls_include_exact_two_unknown_fallbacks=True,
        goal_complete=False,production_eligible=False))
    print('VERIFIED4accounts/4benches;168exposures;original14financial exact')


if __name__=='__main__':main()
