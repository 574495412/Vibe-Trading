"""Seal completed/failed evidence without manufacturing missing account NAV."""
from pathlib import Path
import sqlite3

from common import HERE,read,save,sha


def main():
    assert not (HERE/'evidence_manifest.json').exists(),'Keep completed evidence immutable'
    r=read(HERE/'results.json')
    assert r['native_attempts']==8 and r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==4
    assert len(r['failed_accounts'])==4 and len(r['matched_baseline_checks'])==2
    assert all(a['calendar_cagr'] is None for a in r['failed_accounts'])
    assert r['isolated_artifacts_disabled']==34 and r['selected_new_candidate'] is None and not r['goal_complete']
    assert '31 passed' in (HERE/'tests_reconciled.log').read_text()
    assert '1 passed' in (HERE/'calendar_tests.log').read_text()
    assert read(HERE/'input_verification.json')['passed'] and read(HERE/'tree_verification.json')['passed']
    assert read(HERE/'native_field_audit.json')['passed']
    assert read(HERE/'legacy_default_equivalence.json')['default_ranked_score_paths_exact']
    assert not read(HERE/'runtime/accounts_remaining_v1/completion.json')['source_drift']
    for batch in [HERE/'runtime/accounts_v1',HERE/'runtime/accounts_remaining_v1']:
        metadata=read(batch/'batch_manifest.json')
        for path,digest in metadata['source_hashes'].items():assert sha(path)==digest,path
        with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            count=db.execute("SELECT COUNT(*) FROM artifacts WHERE status='disabled' AND disabled_at IS NOT NULL").fetchone()[0]
            assert count==read(batch/'factor_disable_receipts.json')['total_disabled']
    save(HERE/'validation.json',dict(
        relevant_tests_passed=32,native_model_and_input_helper_lint_passed='All checks passed!' in (HERE/'lint_native_and_helpers.log').read_text(),
        original_lint_log_retained='One unused Path import in the frozen executed training helper;not a scientific failure or cleaned by silently changing its recorded bytes',
        native_attempts=8,completed_accounts=4,actual_initial_benches=4,unknown_direct_accounts=4,
        exact_baseline_paths=2,source_prediction_and_label_checks_passed=True,
        prior_default_behavior_exact=True,native_code_and_account_source_hashes_match=True,
        original_interrupted_batch_preserved=True,remaining_case_only_run_once=True,
        isolated_clones_disabled=34,goal_complete=False))
    files={}
    for path in sorted(HERE.rglob('*')):
        if (not path.is_file() or '__pycache__' in path.parts or path.suffix in {'.pyc','.pyo'}
                or path.name=='evidence_manifest.json' or path.name.endswith(('-shm','-wal'))):continue
        files[str(path)]=sha(path)
    dependencies=dict(read(HERE/'protocol.json')['inputs'])
    prepared=read(HERE/'runtime/inputs_recent/prepared.json')
    dependencies.update(prepared['source_and_input_hashes'])
    root=HERE.parents[2]
    for name in ['AGENTS.md','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md',
                 'agent/tests/test_factor_learning.py','agent/tests/test_annual_forest.py','agent/tests/test_forest_calendar_audit.py','agent/tests/factors/test_core_registry.py']:
        path=root/name;dependencies[str(path)]=sha(path)
    for path,digest in dependencies.items():assert sha(path)==digest,path
    save(HERE/'evidence_manifest.json',dict(files=files,external_dependencies=dependencies,
        predictive_rejection=True,completed_blend_economic_rejection=True,direct_economics_unknown=True,
        goal_complete=False,orders_submitted=0,services_changed=0))
    assert all(sha(path)==digest for path,digest in files.items())
    print('SEALED_MACRO_FOREST',len(files),'files',len(dependencies),'dependencies;goal incomplete',flush=True)


if __name__=='__main__':main()
