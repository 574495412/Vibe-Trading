"""Seal native duration extension, fixed phases and unchanged economic evidence."""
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
    assert r['native_factor_analysis_calls']==r['independent_spearman_checks']==r['independent_group_curve_checks']==120
    assert r['actual_native_account_replays']==r['actual_initial_bench_rows']==4 and len(r['financial_parity'])==4
    assert r['one_month_diagnostic_replicas']==10 and not any(r['full_blend_horizon_qualified'].values())
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    for cohort in ['early','later']:
        add(read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['source_and_input_hashes'])
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==5
        assert read(folder/'completion.json')['tool_success']==2
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        for row in read(folder/'accounts.json'):
            run=Path(row['run_dir']);assert read(run/'state.json')['status']=='success' and len(read(run/'bench_readback.json'))==1
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',
        ROOT/'agent/tests/test_metrics_holding_units.py',ROOT/'agent/tests/test_metrics_holding_period.py',ROOT/'agent/tests/test_metrics.py',ROOT/'agent/tests/test_metrics_net_trades.py']:refs[str(f)]=digest(f)
    assert '95 passed' in (HERE/'tests.log').read_text() and '5 passed' in (HERE/'label_tests.log').read_text()
    assert read(HERE/'correction_notice.json')['prior_artifacts_preserved']
    assert all(a['all_legacy_metric_columns_exact'] and a['own_NAV_return_drawdown_exact'] for a in r['financial_parity'])
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,files=files,immutable_references=refs,
        native_factor_analysis_calls=120,independent_IC_checks=120,independent_group_curve_checks=120,one_month_diagnostic_replicas=10,
        actual_native_account_replays=4,actual_initial_bench_rows=4,new_alpha_candidates=0,exact_baseline_replicas=4,all_legacy_metrics_exact=True,
        targeted_tests_passed=100,disabled_isolated_clones=10,legacy_duration_alias_preserved=True,new_duration_fields_verified=True,
        full_blend_horizon_qualified=r['full_blend_horizon_qualified'],new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_downloads=0,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;120 native diagnostics;4 unchanged benches;100 tests;goal incomplete')

if __name__=='__main__':main()
