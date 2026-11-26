"""Seal completed source falsification while retaining the broader active goal."""
from collections import Counter
import hashlib
from pathlib import Path
import sqlite3

from common import HERE,ROOT,read,save


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    cache={}
    def sha(path):
        p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    r=read(HERE/'results.json');out=HERE/'runtime/accounts_v1'
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==10
    assert not r['failed_accounts'] and not r['selected_new_candidate']
    assert len(r['matched_baseline_checks'])==4 and all(x['equity_positions_targets_exact'] for x in r['matched_baseline_checks'])
    assert not any(x['passed'] for x in r['predictive_gates'])
    assert not any(x['meets_50_25'] for x in r['accounts'])
    assert r['isolated_artifacts_disabled']==12 and not r['goal_complete']
    assert '75 passed' in (HERE/'tests_reconciled.log').read_text()
    assert '3 failed, 72 passed' in (HERE/'tests_initial.log').read_text()
    assert (HERE/'prepare.log').exists() and (HERE/'audit_engine_inputs.log').exists()
    v=read(HERE/'independent_verification.json');engine=read(HERE/'engine_input_audit.json')
    assert v['stock_session_states']==839025 and v['vix_states']==1695 and v['source_arithmetic_verified']
    assert v['executed_native_diagnostic_calls']==36 and v['unique_native_diagnostics']==18
    assert v['earlier_diagnostic_files_byte_identical']==81 and v['max_rsi_absolute_error']<1e-8
    assert engine['native_input_feature_cells_verified']==18050172 and engine['retained_name_sessions_checked']==21577
    assert engine['native_default_csv_parser_exact'] and engine['max_roundtrip_source_literal_error']<1e-10
    assert not read(HERE/'validation_corrections.json')['new_rules_or_thresholds_changed']
    completion=read(out/'completion.json');assert completion['attempts']==completion['tool_success']==10 and not completion['source_drift']
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==10
        assert db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==12
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[0]==12
        for account in r['accounts']:
            run=Path(account['run_dir']);assert read(run/'state.json')['status']=='success'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            b=db.execute('SELECT run_dir,bench_type FROM bench_history WHERE artifact_id=?',(account['artifact_id'],)).fetchall()
            assert b==[(str(run),'initial')]
            p=read(run/'research_provenance.json')
            for name,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/name)==p[key]
    tool_counts=Counter(x['tool'] for x in read(out/'tool_receipts.json'))
    assert sum(n for k,n in tool_counts.items() if 'link' in k)==10
    prep=read(HERE/'runtime/inputs_full_history/prepared.json');deps={}
    mappings=[read(HERE/'protocol.json')['inputs'],prep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],read(HERE/'implementation_freeze.json'),read(out/'batch_manifest.json')['source_hashes'],read(HERE/'workflow_owners.json')['workflow_source_archives']]
    for mapping in mappings:
        for path,digest in mapping.items():assert sha(path)==digest,path;deps[path]=digest
    for receipt in read(HERE/'source_receipts.json'):
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256'];deps[receipt['path']]=receipt['sha256']
    assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    archive=HERE/'runtime/final_owner_sources';archive.mkdir(exist_ok=False)
    for path in [ROOT/'agent/tests/test_connors_strategy.py',ROOT/'agent/tests/test_stock_distribution_cil.py',ROOT/'agent/tests/test_funded_state_selector.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        destination=archive/path.relative_to(ROOT);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(path.read_bytes());deps[str(destination)]=sha(destination)
    from src.factors.registry import Registry
    registry=Registry();core=registry.list(zoo='core');assert len(core)==75 and registry.health()['failed']==0
    assert sum(registry.get(k).meta['stage']=='research' for k in core)==66
    progress=HERE.parent/'multifactor_50_rd_20261111_v1/progress_connors_vix_20261112.json'
    assert read(progress)['milestones_sha256']==sha(HERE/'milestones.json');deps[str(progress)]=sha(progress)
    files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in {'seal.log','evidence_manifest.json'}}
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=deps,research_batch_complete=True,broader_goal_complete=False,native_accounts=10,actual_initial_benches=10,exact_original_controls=4,isolated_clones_disabled=12,executed_factor_analysis_calls=36,unique_diagnostics=18,tests_passed=75,source_rules_not_retuned=True,all_new_candidates_rejected=True,prior_failures_retained=True,core_registry_count=75,core_research_stage_count=66,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0))
    print('SEALED_CONNORS_VIX',len(files),'files',len(deps),'dependencies;10nativeaccounts/benches,75tests;newrules rejected;goal remains incomplete',flush=True)


if __name__=='__main__':main()
