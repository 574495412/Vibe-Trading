"""Seal failed model evidence without manufacturing complete account returns."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
    assert not (HERE/'completion.json').exists()
    cache={}
    def digest(path):
        s=Path(path).stat();k=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if k not in cache:cache[k]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[k]
    refs={}
    def add(mapping):
        for path,h in mapping.items():assert digest(path)==h,path;refs[path]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    assert r['native_attempts']==8 and r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==4
    assert len(r['failed_native_accounts'])==4 and all(a['return_evidence']=='UNKNOWN' for a in r['failed_native_accounts'])
    assert r['total_native_factor_analysis_calls']==90 and len(r['baseline_parity'])==4
    assert not r['predictive_gate_passed'] and not r['production_eligible']
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    for cohort in ['early','later']:
        add(read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['source_and_input_hashes'])
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==16
        assert read(folder/'completion.json')['attempts']==4 and read(folder/'completion.json')['tool_success']==2
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        for a in read(folder/'accounts.json'):
            run=Path(a['run_dir']);failed=a['status']!='ok'
            assert read(run/'state.json')['status']==('failed' if failed else 'success')
            assert len(read(run/'bench_readback.json'))==(0 if failed else 1)
            if failed:assert not (run/'artifacts').exists()
    for coverage in read(HERE/'factor_diagnostic_coverage.json')['original3'].values():
        for row in coverage.values():add({row['factor_csv']:row['factor_sha256'],row['native_ic_summary']:row['native_ic_summary_sha256']})
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',
        ROOT/'agent/tests/factors/test_qlib158_regression.py',ROOT/'agent/tests/factors/test_qlib158_samples.py',ROOT/'agent/tests/factors/test_qlib158_wvma_abs_numerator.py']:refs[str(f)]=digest(f)
    assert '5 passed' in (HERE/'tests.log').read_text() and '54 passed' in (HERE/'formula_tests.log').read_text()
    assert len(read(HERE/'held_event_review.json')['failures'])==4
    verification=read(HERE/'runtime/model/verification.json');assert verification['fitted_months']==57 and verification['fallback_months']==12
    assert verification['future_unfinished_labels_and_features_perturbed_invariant'] and verification['truncated_history_invariant']
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(scope='Completed evaluation of frozen compact Alpha158 model; candidate economics remain UNKNOWN',checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,
        files=files,immutable_references=refs,native_attempts=8,actual_successful_native_accounts=4,actual_initial_bench_rows=4,failed_unknown_return_accounts=4,
        all_planned_accounts_successful=False,historical_candidate_economic_evidence_complete=False,economic_gate_status='UNPROVEN: incomplete candidate accounts',candidate_rejected_for_prediction=True,
        new_registry_economic_features=9,total_economic_model_features=12,missing_indicator_controls=10,native_factor_analysis_calls=90,independent_spearman_checks=90,
        fitted_months=57,fallback_months=12,targeted_tests_passed=59,exact_baseline_replicas=4,disabled_isolated_clones=32,
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,source_HTTP_requests=1,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;4 native benches;4 UNKNOWN failures;90 diagnostics;goal incomplete')

if __name__=='__main__':main()
