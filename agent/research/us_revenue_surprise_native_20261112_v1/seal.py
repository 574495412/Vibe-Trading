"""Seal completed conditional revenue research without claiming goal success."""
from collections import Counter
import hashlib
from pathlib import Path
import sqlite3
from common import HERE,ROOT,read,save


def main():
    assert not (HERE/'evidence_manifest.json').exists();cache={}
    def sha(path):
        p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    r=read(HERE/'results.json');out=HERE/'runtime/accounts_v1';prep=read(HERE/'runtime/inputs_recent/prepared.json')
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8
    assert not r['failed_accounts'] and not r['selected_new_candidate'] and not r['goal_complete']
    assert len(r['matched_baseline_checks'])==2 and all(x['equity_positions_targets_exact_equal'] for x in r['matched_baseline_checks'])
    assert not any(a['meets_50_25'] for a in r['accounts']) and not any(g['passed'] for g in r['predictive_gates'])
    assert '26 passed' in (HERE/'tests_reconciled.log').read_text() and '1 failed, 25 passed' in (HERE/'tests_initial.log').read_text()
    assert (HERE/'verify_unit_admission.log').exists()
    source=read(HERE/'snapshot_receipt.json');ind=read(HERE/'independent_verification.json');unit=read(HERE/'unit_admission_verification.json');screen=read(HERE/'screen_summary.json')
    assert source['issuer_count']==498 and source['months']==81 and source['source_quarter_records']==19515 and source['known_snapshot_clock_checks']==28444
    assert ind['all_match'] and ind['original_quarter_records_checked']==19515 and ind['original_field_contracts_checked']==39030 and ind['original_ratio_values_checked']==13354 and ind['source_snapshot_states_checked']==40338
    assert unit['all_match'] and unit['stock_month_value_and_unit_states_checked']==40095 and unit['unit_blocked_states']==2467
    assert screen['native_factor_analysis_calls']==12 and screen['scalar_factor_states_checked']==19724
    for key in ['source_coverage_masks_exact','baseline_blend_masks_exact','future_input_and_truncation_prefix_exact','all_previous_quote_strings_and_fields_preserved','all_adaptive_budgets_unchanged','native_explicit_combination']:assert screen[key]
    receipts=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(receipts)==12 and all(x['result']['status']=='ok' for x in receipts)
    alias=read(HERE/'score_alias_and_correlation_audit.json');fields=read(HERE/'native_field_audit.json')
    assert alias['source_score_cells_exactly_checked']==83160 and len(alias['native_engine_checks'])==8
    assert all(x['field_matches_current_policy'] for x in alias['native_engine_checks'])
    assert fields['native_score_field_cells_verified']==164568 and fields['native_default_csv_parser_exact']
    clock=read(HERE/'acceptance_clock_audit.json');assert clock['count']==498 and clock['offset_seconds_histogram']=={'0.0':498} and not clock['quarterly_clock_certification']
    correction=read(HERE/'validation_corrections.json');assert not correction['source_formula_or_threshold_changed'] and not correction['financial_accounts_rerun']
    complete=read(out/'completion.json');assert complete['attempts']==complete['tool_success']==8 and not complete['source_drift']
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        assert db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[0]==9
        for a in r['accounts']:
            run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            assert db.execute('SELECT run_dir,bench_type FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()==[(str(run),'initial')]
            provenance=read(run/'research_provenance.json')
            for file,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/file)==provenance[key]
    tool_counts=Counter(t['tool'] for t in read(out/'tool_receipts.json'));assert sum(n for k,n in tool_counts.items() if 'link' in k)==8
    deps={}
    for mapping in [read(HERE/'protocol.json')['inputs'],prep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],read(HERE/'implementation_freeze.json'),read(out/'batch_manifest.json')['source_hashes'],read(HERE/'workflow_owners.json')['workflow_source_archives'],source['sources'],source['files'],clock['dependencies']]:
        for p,h in mapping.items():assert sha(p)==h,p;deps[p]=h
    for receipt in read(HERE/'source_receipts.json'):assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256'];deps[receipt['path']]=receipt['sha256']
    assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    assert 'Version 2, June 1991' in (HERE/'runtime/reference/LICENSE').read_text()
    from src.factors.registry import Registry
    registry=Registry();core=registry.list(zoo='core');assert len(core)==77 and registry.health()['failed']==0 and sum(registry.get(k).meta['stage']=='research' for k in core)==68
    archive=HERE/'runtime/final_owner_sources';archive.mkdir(exist_ok=False)
    for p in [ROOT/'agent/tests/test_sec_revenue_surprise.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        dest=archive/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes());deps[str(dest)]=sha(dest)
    progress=HERE.parent/'multifactor_50_rd_20261111_v1/progress_revenue_surprise_20261112.json';assert read(progress)['milestones_sha256']==sha(HERE/'milestones.json');deps[str(progress)]=sha(progress)
    files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in {'seal.log','evidence_manifest.json'}}
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=deps,research_batch_complete=True,broader_goal_complete=False,native_accounts=8,actual_initial_benches=8,exact_original_controls=2,isolated_clones_disabled=9,native_factor_analysis_calls=12,tests_passed=26,original_quarter_records=19515,verified_issuer_snapshot_states=40338,verified_security_unit_states=40095,scalar_factor_states=19724,core_registry_count=77,core_research_stage_count=68,source_hypotheses_not_retuned=True,prior_failures_retained=True,all_new_candidates_rejected=True,quarterly_clock_certification=False,independent_oos=False,production_eligible=False,new_SEC_requests=0,new_market_requests=0,new_corporate_action_requests=0,new_dividend_requests=0,orders_submitted=0,services_changed=0))
    print('SEALED_REVENUE_SURPRISE',len(files),'files',len(deps),'dependencies;8nativebenches,12diagnostics,26tests;newcandidates rejected;broadergoal incomplete',flush=True)


if __name__=='__main__':main()
