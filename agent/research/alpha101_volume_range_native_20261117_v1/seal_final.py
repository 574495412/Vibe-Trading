"""Seal rejected native diagnostics without changing original experiment files."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sqlite3
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE/'evidence_manifest.json').exists()
    dependencies={}; custody=[]
    def check(files, replacements=None):
        for source, digest in files.items():
            actual=Path((replacements or {}).get(source,source))
            assert sha(actual)==digest,(source,str(actual))
            key=str(actual)
            if key in dependencies: assert dependencies[key]==digest,key
            dependencies[key]=digest
            if key!=source: custody.append(dict(original_owner=source,exact_archive=key,sha256=digest))
    loader=str(ROOT/'agent/backtest/loaders/alpha101_inputs.py')
    original=read(HERE/'implementation_freeze.json')
    check(original['files'],{loader:str(HERE/'references/legacy_optin_alpha101_inputs.py.txt')})
    check(original['input_hashes'])
    corrected=read(HERE/'implementation_freeze_exact_cov.json')
    check(corrected['files']);check(corrected['input_hashes'])
    check(read(HERE/'audit_source_freeze.json')['files'])
    expected_protocols={
        'protocol.json':'df1281185e713396baaa8107e6aee059ee6e7e09d7e26795d2fe28c1d0f3b36e',
        'protocol_exact_cov.json':'338b7239f60a7ac09a3e662aa678c7b9963eebe091e1fb31716ba7001d9022a6'}
    check({str(HERE/name):digest for name,digest in expected_protocols.items()})
    old=read(HERE/'prior_owner_custody.json')
    prior_loader=read(HERE.parent/'alpha101_bounded_native_20261116_v1/implementation_freeze.json')['files'][loader]
    assert old['prior_sha256']==prior_loader
    check({loader:prior_loader},{loader:old['exact_prior_copy']})
    coretest=str(ROOT/'agent/tests/factors/test_core_registry.py')
    prior_core=read(HERE.parent/'rd_capital_source_native_20261117_v1/evidence_manifest.json')['files'][coretest]
    check({coretest:prior_core},{coretest:str(HERE/'references/prior_core118_test.py.txt')})
    save(HERE/'owner_custody_resolution.json',dict(unchanged_original_freeze_files=True,
        records=custody,current_loader_sha256=sha(loader),current_core_test_sha256=sha(coretest),
        old_hashes_resolved_to_exact_archives_not_new_live_paths=True))
    screens=[read(HERE/'screen_results.json'),read(HERE/'screen_results_exact_cov.json')]
    assert sum(s['actual_factor_analysis_calls']for s in screens)==48
    assert sum(s['actual_primary_Registry_calls']for s in screens)==828
    for s in screens:
        assert not s['actual_Registry_errors'] and not s['native_accounts']and not s['native_benches']
        assert all(not v['predictive_gate']and not v['conditional_account_admission']for v in s['states'].values())
    scores=read(HERE/'independent_score_verification.json')
    diagnostics=read(HERE/'independent_diagnostic_verification.json')
    compatibility=read(HERE/'actual_default_legacy_compatibility.json')
    assert scores['mathematical_factor_cells_checked']==300152
    assert scores['exact013_full_math_compatibility']and not scores['legacy013_full_math_compatibility']
    assert scores['max_scalar_factor_errors']['core_alpha013_exact_rank_cov']==0
    assert scores['legacy013_mathematical_rank_differences']==21717
    assert diagnostics['actual_FA_calls']==48 and diagnostics['independent_SciPy_IC_rows']==3472
    assert diagnostics['group_index_cells']==17360 and diagnostics['verified_5session_labels']==85266
    assert compatibility['default_and_first_legacy_scores_exact']and compatibility['total_actual_Registry_calls']==18
    prefix_calls=0
    for runtime in ['runtime','runtime_exact_cov']:
        p=read(HERE/runtime/'prefix_checks.json');assert p['future_and_truncation_exact']and len(p['anchors'])==3
        prefix_calls+=p['actual_native_recomputations']
    assert prefix_calls==24
    assert '35 passed, 135 warnings'in(HERE/'tests_corrected_final.log').read_text()
    pages=read(HERE/'native_doc_readback.json')
    assert len(pages)==5 and all(p['status']=='ok'and not p['truncated']for p in pages)
    reuse=read(HERE/'source_reuse.json')
    assert sha(HERE/'references/101_formulaic_alphas_v3.pdf')==reuse['paper_sha256']
    assert not reuse['new_source_HTTP']and not reuse['new_market_SEC_news_action_requests']
    disabled=0
    for store in diagnostics['stores']:
        path=Path(store['snapshot']);check({str(path):store['sha256']})
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
            n=db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled'").fetchone()[0]
            assert n==store['disabled']==db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]
            disabled+=n
    assert disabled==4
    baseline=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    assert len(baseline)==14;check(baseline)
    owners={Path(p)for p in original['files']if not Path(p).is_relative_to(HERE)}
    owners.update(Path(p)for p in corrected['files']if not Path(p).is_relative_to(HERE))
    owners.update(ROOT/p for p in ['agent/backtest/loaders/alpha101_inputs.md',
        'agent/src/factors/zoo/core/alpha013_exact_rank_cov.md','agent/src/skills/factor-research/SKILL.md',
        'agent/src/skills/strategy-dev-manager/SKILL.md'])
    for source in sorted(owners):
        target=HERE/'owner_sources'/source.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        check({str(source):sha(source)})
    save(HERE/'results.json',dict(status='native_three_alpha_hypotheses_and_one_numeric_revision_rejected',
        economic_hypotheses=3,numerical_revisions=1,actual_native_FA_calls=48,actual_Registry_calls=870,
        original_FA_calls=36,corrected_FA_calls=12,new_Registry_definitions=1,new_independent_alpha_mechanisms=0,
        core_inventory=119,core_inventory_is_accepted_alphas=False,screen_states=[s['states']for s in screens],
        independent_scores=scores,independent_diagnostics=diagnostics,compatibility=compatibility,
        isolated_records_disabled=disabled,new_native_accounts=0,new_actual_benches=0,
        conditional_account_admission=False,calendar_cagr=None,max_drawdown=None,tests_passed=35,
        original14financial_files_exact=baseline,new_accepted_stock_alphas=0,independent_OOS=False,
        production_eligible=False,goal_complete=False,new_market_SEC_news_dividend_action_requests=0,
        orders=0,services_changed=False))
    files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts
        and p.name!='seal_final.log'and not p.name.endswith(('-wal','-shm'))}
    for path,digest in dependencies.items():
        if path in files:assert files[path]==digest,path
        files[path]=digest
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
        unique_files=len(files),actual_native_FA_calls=48,actual_Registry_calls=870,new_native_accounts=0,
        actual_benches=0,original14financial_files_unchanged=True,goal_complete=False))
    for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)


if __name__=='__main__':main()
