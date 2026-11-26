"""Close the native input rejection; preserve code and exact prior evidence."""
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
import sqlite3
from common import HERE,ROOT,read,save,sha


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    dependencies={}
    def check(files):
        for path,digest in files.items():
            assert sha(path)==digest,path
            if path in dependencies:assert dependencies[path]==digest,path
            dependencies[path]=digest
    for name in ['implementation_freeze.json','implementation_freeze_v2.json','completion_freeze.json','screen_freeze.json','audit_freeze.json','audit_freeze_v2.json']:
        check(read(HERE/name)['files'])
    check(read(HERE/'sec_source_freeze.json'))
    check(read(HERE/'runtime_v2/source_dependencies.json'))
    check(read(HERE/'runtime_v2/peer_dependencies.json'))
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')=='44137e01baefb78620ce8b3aa86ddda67b1e1728ebaf5a8028d7d89ec707750a'
    screen=read(HERE/'screen_results.json');inputs=read(HERE/'input_verification_v3.json')
    independent=read(HERE/'independent_input_verification.json');causal=read(HERE/'Registry_actual_future_verification.json')
    assert not screen['input_coverage_gate']and not screen['conditional_account_admission']and screen['actual_factor_analysis_calls']==0
    assert screen['minimum_joint_stocks']==31 and screen['maximum_joint_stocks']==51
    assert inputs['raw_finite_cells']==1778 and inputs['stock_month_snapshots']==44550
    assert independent['original_annual_field_cells_checked']==89100 and independent['calendar_lag_cells_checked']==124740
    assert independent['scalar_factor_cells_checked']==1778 and independent['scalar_maximum_error']==0
    assert causal['total_native_Registry_calls']==14
    assert '81 passed'in(HERE/'tests_final.log').read_text()and len(read(HERE/'native_doc_readback.json'))==5
    assert not(HERE/'runtime_v2/accounts').exists()
    baseline=read(p['inputs']['baseline_readback']['path'])['original14financial_files_exact'];check(baseline)
    snapshot=Path(independent['snapshot']);check({str(snapshot):independent['snapshot_sha256']})
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM artifacts').fetchone()[0]==1
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
    prior=read(HERE/'prior_registry_test_custody.json')
    prior_hash=read(prior['prior_manifest'])['files'][str(ROOT/'agent/tests/factors/test_core_registry.py')]
    assert sha(prior['exact_prior_source_copy'])==prior['prior_sha256']==prior_hash
    check({prior['exact_prior_source_copy']:prior_hash,prior['prior_manifest']:prior['prior_manifest_sha256']})
    owners=[ROOT/name for name in ['agent/backtest/loaders/annual_rd_capital_inputs.py','agent/backtest/loaders/annual_rd_capital_inputs.md',
        'agent/backtest/loaders/reported_proxy_close.py','agent/backtest/loaders/industry_peer_inputs.py',
        'agent/src/factors/zoo/core/rd_capital_small_proxy.py','agent/src/factors/registry.py',
        'agent/tests/test_rd_capital_inputs.py','agent/tests/test_reported_proxy_close.py','agent/tests/factors/test_core_registry.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    for source in owners:
        archive=HERE/'owner_sources'/source.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(source.read_bytes())
    save(HERE/'results.json',dict(status='native_input_coverage_rejected',factor_id=p['factor_id'],
        source_formula=p['source_formula'],source12monthportfolio_replicated=False,
        input_verification=inputs,independent_verification=independent,screen=screen,
        native_Registry_calls=14,native_factor_analysis_calls=0,new_accepted_stock_alphas=0,
        core_inventory=dict(total=118,upstream=3,research=109,validated_crypto=6),
        maximum_cached_peer_absPearson=.6878770336842879,related_failed_RD_family=True,
        new_native_accounts=0,new_actual_benches=0,isolated_factor_disabled=1,
        calendar_cagr=None,max_drawdown=None,tests_passed=81,original14financial_files_exact=baseline,
        original_five_minute_snapshot_preserved=True,late_MLM_share_stays_unknown=True,
        independent_OOS=False,production_eligible=False,goal_complete=False,
        new_market_SEC_dividend_action_requests=0,orders=0,services_changed=False))
    files={str(path):sha(path)for path in HERE.rglob('*')if path.is_file()and '__pycache__'not in path.parts
        and path.name!='seal_final.log'and not path.name.endswith(('-wal','-shm'))}
    files.update(dependencies)
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),actual_native_Registry_calls=14,actual_native_FA_calls=0,native_accounts=0,actual_benches=0,
        original14financial_files_unchanged=True,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
