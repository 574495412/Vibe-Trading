"""Seal a rejected native characteristic;never manufacture an account bench."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess

from common import HERE,ROOT,read,sha,save


def main():
    target=HERE/'evidence_manifest.json';assert not target.exists()
    r=read(HERE/'screen_results.json');v=read(HERE/'independent_verification.json');result=read(HERE/'results.json')
    assert r['actual_factor_analysis_calls']==3 and not r['conditional_account_admission']
    assert r['input_coverage_gate']and not r['predictive_gate']and not r['duplicate']
    assert v['stock_decision_states_checked']==20790 and v['finite_products_checked']==20360
    assert v['actual_IC_rows_verified']==84 and v['actual_group_NAV_points_verified']==420
    assert v['isolated_SQLite_status']=='disabled'and v['actual_bench_rows']==result['actual_native_funded_accounts']==0
    frozen=read(HERE/'implementation_freeze.json')
    dependencies=read(HERE/'runtime/analysis/additional_input_hashes.json')
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**dependencies}.items():assert sha(p)==h,p
    tests=read(HERE/'test_receipt.json');assert tests['passed']==28 and sha(HERE/'tests.log')==tests['log_sha256']
    for p,h in tests['source_hashes'].items():assert sha(p)==h,p
    peer=read(HERE/'supplemental_owner_receipt.json')
    assert sha(peer['prior_prepared_path'])==peer['prior_prepared_sha256']
    for p,h in peer['owner_hashes'].items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    save(target,dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},native_owner_hashes=frozen['owner_hashes'],
        input_hashes={**frozen['input_hashes'],**dependencies},supplemental_owner_receipt=peer,
        registry_definitions_added=1,related_tests_passed=28,new_native_FA_calls=3,
        independent_stock_decision_states=20790,independent_daily_gross_terms=426113,
        independent_IC_rows=84,independent_group_NAV_points=420,
        input_support_passed=True,predictive_gate_passed=False,scoped_duplicate=False,
        technical_failures_retained=2,primary_scores_unchanged_after_verifier_fix=True,
        isolated_artifact_disabled=True,new_funded_accounts=0,actual_bench_rows=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False,production_eligible=False,
        news_collector_owners_unchanged=True,new_financial_HTTP=0,orders=0,services_changed=False))
    print('SEALED_REJECTED_OVERNIGHT_CHARACTERISTIC',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
