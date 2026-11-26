"""Seal actual negative monthly prediction evidence and the label discrepancy."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sqlite3,shutil
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not (HERE/'evidence_manifest.json').exists()
    verified=read(HERE/'independent_verification.json');screen=read(HERE/'screen_results.json')
    assert verified['status']=='verified_negative_next_monthend_candidate'
    assert not screen['conditional_account_admission']and not screen['predictive_gate']
    discrepancy=read(HERE/'label_contract_discrepancy.json')
    assert discrepancy['source_before_result_frozen_SHA']==discrepancy['source_current_SHA']
    assert not discrepancy['numeric_inputs_changed']
    freeze=read(HERE/'implementation_freeze.json')
    for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'initial_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=52,failures=0,errors=0,skipped=0)
    save('actual_process_receipt.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),
        checks=dict(session_id=68462,actual_exit_code=0,JUnit=counts,source_sha256=sha(HERE/'initial_checks.xml')),
        first_runner=dict(session_id=9912,actual_exit_code=1,new_exposure=0,new_factor_analysis=0),
        final_runner=dict(session_id=90347,actual_exit_code=0),independent_audit=dict(session_id=17551,actual_exit_code=0),
        actual_factor_analysis_calls=3,new_accounts=0,new_benches=0,goal_complete=False))
    artifact=read(HERE/'runtime/registration.json')['artifact']['id']
    with sqlite3.connect((HERE/'runtime/sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
        status=db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert status=='disabled'and benches==0
    save('completion.json',dict(status='rejected_actual_next_monthend_signal',hypothesis_scope_discrepancy='Frozen21sessionprose conflicts with hash-frozen next-month-end labels;not a fixed21session test',
        actual_native_factor_calls=3,new_accepted_alphas=0,core_definitions=99,new_registry_definitions=0,new_accounts=0,
        actual_benches=benches,factor_status=status,calendar_CAGR=None,max_drawdown=None,goal_complete=False,
        no_orders_or_services=True,no_postresult_parameter_or_label_change=True))
    owner_paths=[Path(p)for p in freeze['owner_hashes']]+[ROOT/'agent/backtest/loaders/usmpd_beta_inputs.md',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']
    for p in owner_paths:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
    assert shutil.disk_usage(HERE).free>1024**3
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in ['seal.json','evidence_manifest.json']}
    save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
    for p,h in files.items():assert sha(p)==h,p
    save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
