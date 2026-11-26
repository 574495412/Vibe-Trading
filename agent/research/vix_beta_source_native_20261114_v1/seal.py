"""Seal completed native diagnostics and a retained rejected hypothesis."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess

from common import HERE,ROOT,read,sha,save


def main():
    target=HERE/'evidence_manifest.json';assert not target.exists()
    r=read(HERE/'screen_results.json');v=read(HERE/'independent_verification.json');result=read(HERE/'results.json')
    assert r['actual_factor_analysis_calls']==3 and r['input_coverage_gate']and not r['predictive_gate']and not r['duplicate']
    assert not r['conditional_account_admission']and r['raw_finite_cells']==20381
    assert v['stock_decision_states_checked']==20790 and v['finite_scalar_regressions_checked']==20381
    assert v['independent_daily_pairs']==407619 and v['actual_IC_rows_verified']==84 and v['actual_group_NAV_points_verified']==420
    assert v['isolated_SQLite_status']=='disabled'and v['actual_bench_rows']==result['actual_native_funded_accounts']==0
    frozen=read(HERE/'implementation_freeze.json');extra=read(HERE/'runtime/analysis/additional_input_hashes.json')
    verified=read(HERE/'verification_freeze.json')
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**extra,**verified['owner_hashes']}.items():assert sha(p)==h,p
    tests=read(HERE/'test_receipt.json');assert tests['passed']==25 and sha(HERE/'tests.log')==tests['log_sha256']
    for p,h in tests['source_hashes'].items():assert sha(p)==h,p
    original=read(HERE/'test_owner_preservation.json')
    assert sha(HERE/'owner_before/test_core_registry.py')==original['before_sha256']
    assert sha(original['original_dirty_test_path'])==original['after_sha256']
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    save(target,dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},native_owner_hashes=frozen['owner_hashes'],
        independent_verifier_hashes=verified['owner_hashes'],input_hashes={**frozen['input_hashes'],**extra},
        registry_definitions_added=1,current_core_inventory=95,current_research_core=86,accepted_new_stock_alphas=0,
        related_tests_passed=25,new_native_FA_calls=3,independent_stock_decision_states=20790,
        independent_scalar_regressions=20381,independent_daily_pairs=407619,
        independent_IC_rows=84,independent_group_NAV_points=420,
        input_support_passed=True,predictive_gate_passed=False,scoped_duplicate=False,
        technical_preflight_failures_preserved=True,source_author_pdf403_preserved=True,
        isolated_artifact_disabled=True,new_funded_accounts=0,actual_bench_rows=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False,production_eligible=False,
        historical_publication_certified=False,news_collector_owners_unchanged=True,
        new_financial_HTTP=0,orders=0,services_changed=False))
    print('SEALED_REJECTED_VIX_BETA',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
