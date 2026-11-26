"""Seal validated custody engineering,retained errors and source UNKNOWNs."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,difflib
from debug_native_failure import effective_owners

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'seal.json').exists()
    v=read(HERE/'independent_verification.json');assert v['status']=='verified'and v['actual_initial_benches']==4 and v['source_full_window_UNKNOWN']==2
    check=read(HERE/'post_validation_receipt.json');assert check['status']=='passed'and check['actual_exit_code']==0 and check['JUnit_counts']==dict(tests=206,errors=0,failures=0,skipped=0)
    assert sha(HERE/'required_checks.xml')==check['xml_sha256']and sha(HERE/'required_checks.log')==check['log_sha256']
    for p,h in check['source_hashes'].items():assert sha(p)==h,p
    hashes={**effective_owners(),**read(HERE/'implementation_freeze.json')['input_hashes']}
    for p,h in hashes.items():assert sha(p)==h,p
    protocol=read(HERE/'protocol.json');old=Path(protocol['source_study']);old_rows=read(old/'runtime/accounts.json');rows=read(HERE/'runtime/accounts.json')
    config_deltas=[]
    for row in rows:
        if row['technical_fixture']:continue
        previous=next(x for x in old_rows if x['key']==row['key']);before=read(Path(previous['run_dir'])/'config.json');after=read(Path(row['run_dir'])/'config.json')
        assert sha(Path(previous['run_dir'])/'code/signal_engine.py')==sha(Path(row['run_dir'])/'code/signal_engine.py')
        before.pop('artifact_id');after.pop('artifact_id')
        if row['source_strategy']:before['us_cash_unit_known_cash_merger_retirement']=True
        assert before==after,row['key'];config_deltas.append(dict(key=row['key'],source_signal_exact=True,only_config_changes='artifact_id plus explicit native custody option for source'))
    for p,h in read(HERE/'owner_before_manifest.json').items():
        before=HERE/'owner_before'/Path(p).name;assert sha(before)==h
        (HERE/('scope_'+Path(p).stem+'.diff')).write_text(''.join(difflib.unified_diff(before.read_text().splitlines(keepends=True),Path(p).read_text().splitlines(keepends=True),fromfile=str(before),tofile=p)))
    current_test=ROOT/'agent/tests/test_cash_unit_known_cash_merger.py';target=HERE/'post_validation_owner'/current_test.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(current_test,target)
    preserved=[]
    for name in ['turtle_system2_native_20261114_v1','cash_unit_ladder_native_20261114_v1','turtle_source_native_20261114_v1']:
        path=HERE.parent/name/'evidence_manifest.json';m=read(path)
        for p,h in m['files'].items():assert sha(p)==h,p
        preserved.append(dict(study=name,files=len(m['files']),manifest_sha256=sha(path)))
    for receipt in read(HERE/'tick_source_receipts.json'):assert sha(receipt['path'])==receipt['sha256']
    save(HERE/'scope_and_preservation.json',dict(prior_sealed_studies_unchanged=preserved,source_and_control_config_deltas=config_deltas,financial_owner_code_unchanged_after_initial_freeze=True,sole_test_fixture_amendment=read(HERE/'validation_amendment.json'),source_performance_remains_UNKNOWN=True))
    assert shutil.disk_usage(HERE).free>1024**3
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in {'evidence_manifest.json','seal.json'})
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files={str(p):sha(p)for p in files},logical_bytes=sum(p.stat().st_size for p in files),source_full_window_return='UNKNOWN',goal_complete=False))
    for p,h in read(HERE/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    output=dict(status='SEALED_CUSTODY_VALIDATED_SOURCE_UNKNOWN',files=len(files),logical_bytes=sum(p.stat().st_size for p in files),manifest_sha256=sha(HERE/'evidence_manifest.json'),predeclared_native_attempts=6,complete_technical_accounts=2,complete_baseline_accounts=2,source_UNKNOWN_attempts=2,actual_initial_benches=4,auxiliary_native_exception_replay=1,distinct_final_tests_passed=206,launch_timing_error_preserved=True,source_calendar_CAGR=None,source_max_drawdown=None,goal_complete=False,free_disk_bytes=shutil.disk_usage(HERE).free)
    save(HERE/'seal.json',output);print(json.dumps(output),flush=True)

if __name__=='__main__':main()
