"""Seal a rejected native factor study;do not claim strategy returns."""
from datetime import datetime,timezone
import json,sqlite3,subprocess
from common import HERE,ROOT,read,save,sha

def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');r=read(HERE/'screen_results.json');v=read(HERE/'independent_verification.json');i=read(HERE/'input_verification.json');out=HERE/'runtime/analysis'
    assert r['actual_factor_analysis_calls']==3 and not r['predictive_gate']and not r['conditional_account_admission']and r['input_coverage_gate']and not r['duplicate']
    assert v['stock_month_states_checked']==20790 and v['eligible_Decimal_ratios_checked']==2893
    assert v['actual_IC_rows_verified']==84 and v['actual_group_NAV_points_verified']==420
    assert v['isolated_SQLite_status']=='disabled'and v['actual_bench_rows']==0
    artifact=read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True)as db:
        assert db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]=='disabled'
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==0
    frozen=read(HERE/'implementation_freeze.json')
    for path,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(out/'additional_input_hashes.json')}.items():assert sha(path)==h,path
    for source in read(HERE/'source_receipts.json'):assert sha(source['path'])==source['sha256']
    t=read(HERE/'test_receipt.json');assert t['passed']==54 and sha(HERE/'tests_final.log')==t['log_sha256']
    baseline_path=HERE.parent/'hrp_allocation_native_20261113_v1/results.json'
    base=read(baseline_path)['accounts'][0]
    assert abs(base['calendar_cagr']-.343956956520882)<1e-15 and abs(base['max_drawdown']+.19977213086955625)<1e-15
    summary=dict(status='REJECTED_PREDICTIVE_GATE',summaries=r['summaries'],new_registry_research_definitions=1,new_accepted_factors=0,actual_native_factor_analysis_calls=3,eligible_factor_values=i['raw_finite_cells'],known_stocks_min=min(i['known_by_decision'].values()),known_stocks_max=max(i['known_by_decision'].values()),source_field_cells_independently_checked=v['known_source_field_cells_checked'],independent_IC_rows=84,independent_group_NAV_points=420,passed_tests=54,new_test_cases=21,actual_SQLite_status='disabled',actual_initial_bench_rows=0,new_accounts=0,calendar_cagr=None,max_drawdown=None,baseline=dict(source=str(baseline_path),sha256=sha(baseline_path),calendar_cagr=base['calendar_cagr'],max_drawdown=base['max_drawdown']),new_financial_SEC_requests=0,new_market_requests=0,new_dividend_action_requests=0,orders=0,services_changed=False,goal_complete=False,production_eligible=False)
    save(HERE/'results.json',summary)
    target=HERE/'evidence_manifest.json';files=sorted(f for f in HERE.rglob('*')if f.is_file()and f!=target and '__pycache__'not in f.parts)
    assert sum(f.stat().st_size for f in files)<=p['storage']['maximum_study_bytes']
    save(target,dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),files={str(f):sha(f)for f in files},input_hashes=frozen['input_hashes'],additional_input_hashes=read(out/'additional_input_hashes.json'),native_owner_hashes=frozen['owner_hashes'],status=summary['status'],actual_native_factor_analysis_calls=3,actual_native_accounts=0,actual_bench_rows=0,goal_complete=False,production_eligible=False))
    print('SEALED_CASH_PRODUCTIVITY_FAILURE',len(files),sum(f.stat().st_size for f in files),sha(target),flush=True)

if __name__=='__main__':main()
