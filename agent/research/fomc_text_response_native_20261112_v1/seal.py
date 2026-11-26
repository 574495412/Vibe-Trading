"""Seal native text-response failures;the broader return goal stays active."""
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
    out=HERE/'runtime/accounts_v1';r=read(HERE/'results.json');prep=read(HERE/'runtime/inputs_recent/prepared.json')
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8
    assert not r['failed_accounts'] and not r['selected_new_candidate'] and not r['goal_complete']
    assert len(r['matched_baseline_checks'])==2 and all(x['equity_positions_targets_exact_equal'] for x in r['matched_baseline_checks'])
    assert not any(a['meets_50_25'] for a in r['accounts']) and not any(g['passed'] for g in r['predictive_gates'])
    assert '36 passed' in (HERE/'tests_source_formats.log').read_text()
    assert '1 failed, 33 passed' in (HERE/'tests_initial.log').read_text()
    assert (HERE/'prepare.log').exists() and (HERE/'evaluate.log').exists()
    correction=read(HERE/'validation_corrections.json');assert correction['source_events_removed']==0 and not correction['thresholds_or_formula_changed'] and not correction['financial_accounts_rerun']
    screen=read(HERE/'screen_summary.json');assert screen['native_factor_analysis_calls']==12 and screen['documents']==38 and screen['known_novelty']==37 and screen['completed_reaction_windows']==37
    for key in ['future_text_weights_prices_and_truncation_prefix_exact','all_previous_quote_strings_and_fields_preserved','weighted_and_unweighted_finite_masks_equal','blend_baseline_finite_masks_equal','all_adaptive_budgets_unchanged']:assert screen[key]
    receipts=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(receipts)==12 and all(r['result']['status']=='ok' for r in receipts)
    independent=read(HERE/'independent_verification.json');assert independent['all_match'] and independent['source_documents']==38 and independent['independent_lxml_tokens']==10362 and independent['stock_event_response_states']==18315 and independent['stock_decision_moment_cells']==83160
    assert independent['max_novelty_absolute_error']<2e-12 and independent['max_response_absolute_error']<1e-12 and independent['max_moment_absolute_error']<1e-12
    alias=read(HERE/'score_alias_and_correlation_audit.json');assert alias['source_score_cells_exactly_checked']==83160 and len(alias['native_engine_checks'])==8 and all(x['field_matches_current_policy'] for x in alias['native_engine_checks'])
    native=read(HERE/'native_field_audit.json');assert native['native_score_field_cells_verified']==164568 and native['native_default_csv_parser_exact'] and len(native['accounts'])==8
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
    tools=Counter(x['tool'] for x in read(out/'tool_receipts.json'));assert sum(v for k,v in tools.items() if 'link' in k)==8
    deps={}
    for mapping in [read(HERE/'protocol.json')['inputs'],prep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],read(HERE/'implementation_freeze.json'),read(out/'batch_manifest.json')['source_hashes'],read(HERE/'workflow_owners.json')['workflow_source_archives']]:
        for p,h in mapping.items():assert sha(p)==h,p;deps[p]=h
    assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    sources=read(HERE/'source_receipts.json')+[s for s in read(HERE.parent/'macro_news_native_20261112_v1/fed_source_receipts.json') if s.get('classification')=='rate_statement']
    for source in sources:assert source['status']==200 and sha(source['path'])==source['sha256'];deps[source['path']]=source['sha256']
    from src.factors.registry import Registry
    registry=Registry();core=registry.list(zoo='core');assert len(core)==76 and registry.health()['failed']==0 and sum(registry.get(k).meta['stage']=='research' for k in core)==67
    archive=HERE/'runtime/final_owner_sources';archive.mkdir(exist_ok=False)
    for source in [ROOT/'agent/tests/test_fomc_text_response.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        destination=archive/source.relative_to(ROOT);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(source.read_bytes());deps[str(destination)]=sha(destination)
    progress=HERE.parent/'multifactor_50_rd_20261111_v1/progress_fomc_text_20261112.json';assert read(progress)['milestones_sha256']==sha(HERE/'milestones.json');deps[str(progress)]=sha(progress)
    files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in {'seal.log','evidence_manifest.json'}}
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=deps,research_batch_complete=True,broader_goal_complete=False,native_accounts=8,actual_initial_benches=8,exact_original_controls=2,isolated_clones_disabled=9,native_factor_analysis_calls=12,tests_passed=36,source_documents=38,completed_windows=37,core_registry_count=76,core_research_stage_count=67,source_hypotheses_not_retuned=True,prior_failures_retained=True,all_new_candidates_rejected=True,independent_oos=False,production_eligible=False,new_event_requests=7,new_method_requests=1,new_market_requests=0,new_corporate_action_requests=0,orders_submitted=0,services_changed=0))
    print('SEALED_FOMC_TEXT_RESPONSE',len(files),'files',len(deps),'dependencies;8nativebenches,12diagnostics,36tests;newcandidates rejected;broadergoal incomplete',flush=True)


if __name__=='__main__':main()
