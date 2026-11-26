"""Seal the native annual-D1 factor and its rejected account experiment."""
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
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==12
    assert not r['failed_unknown_accounts'] and len(r['baseline_parity'])==4
    assert r['native_factor_analysis_calls']==r['independent_IC_checks']==r['independent_group_curve_checks']==32
    assert r['distinct_complete_financial_paths']==8 and len(r['identical_financial_path_groups'])==4
    assert r['candidate_rejected'] and not r['economic_gate'] and not r['predictive_gate']
    assert sum(a['independent_asset_year_fits'] for a in r['annual_fit_verification'])==3909
    assert r['overlap_2022_consistency']['common_symbols']==493 and r['overlap_2022_consistency']['max_r2_difference']==0
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    for cohort in p['cohorts']:
        prep=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json');add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes'])
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==10
        assert read(folder/'completion.json')['attempts']==read(folder/'completion.json')['tool_success']==6
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==6
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        for a in read(folder/'accounts.json'):
            run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success' and len(read(run/'bench_readback.json'))==1
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',
        ROOT/'agent/tests/test_price_delay_inputs.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/backtest/engines/cash_rebalance_retry.py']:refs[str(f)]=digest(f)
    assert '14 passed' in (HERE/'tests.log').read_text() and read(HERE/'setup_correction.json')['before_any_new_factor_or_account_results']
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,files=files,immutable_references=refs,
        actual_native_attempts=12,actual_complete_native_accounts=12,actual_initial_bench_rows=12,unknown_return_accounts=0,exact_original_baseline_replicas=4,distinct_complete_financial_paths=8,
        native_factor_analysis_calls=32,independent_IC_and_group_checks=32,native_annual_delay_factor_added=1,annual_fit_oracle_evaluations=3909,overlap_duplicate_asset_years=493,unique_fitted_asset_years=3416,
        targeted_tests_passed=14,disabled_isolated_clones=20,candidate_rejected=True,economic_gate=False,predictive_gate=False,
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,source_captures=3,repository_metadata_lookups=1,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;12 native benches;32 diagnostics;3909 fit oracles;candidate rejected;goal incomplete')

if __name__=='__main__':main()
