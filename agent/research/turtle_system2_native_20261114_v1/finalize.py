"""Seal the actual source UNKNOWNs and controls without financial promotion."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,shutil,difflib

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'seal.json').exists()
    v=read(HERE/'independent_lifecycle_verification.json');assert v['status']=='verified'and v['actual_initial_benches']==2 and v['native_source_UNKNOWN']==2
    assert read(HERE/'independent_input_verification.json')['status']=='verified'
    assert '155 passed'in(HERE/'tests_final.log').read_text()and '2 passed'in(HERE/'storage_tests.log').read_text()
    frozen=read(HERE/'execution_freeze_v2.json')
    for group in ['owner_hashes','input_hashes']:
        for p,h in frozen[group].items():assert sha(p)==h,p
    rows=read(HERE/'runtime/accounts.json')
    for row in rows:
        if not row['source_strategy']:continue
        cfg=read(Path(row['run_dir'])/'config.json');ref=next(x for x in rows if x['key']=='baseline_'+row['key'].rsplit('_',1)[1]);control=read(Path(ref['run_dir'])/'config.json')
        for k in ['codes','start_date','end_date','evaluation_start_date','initial_cash','interval','leverage','us_cash_account','us_whole_shares','us_corporate_actions','us_settlement_dates','us_commission','us_minimum_fee','slippage_us','research_account_return_basis']:
            assert cfg[k]==control[k],k
        assert cfg['us_cash_unit_limits']==read(HERE/'runtime/inputs/unit_limits.json')
    d=read(HERE/'native_debug_result.json');original=read(Path(d['original_run'])/'config.json');original.pop('artifact_id');original.pop('bench_type')
    assert original==read(Path(d['debug_run'])/'config.json')
    assert sha(Path(d['original_run'])/'code/signal_engine.py')==sha(Path(d['debug_run'])/'code/signal_engine.py')
    preserved=[]
    for name in ['turtle_source_native_20261114_v1','cash_buy_stop_native_20261114_v1','cash_unit_ladder_native_20261114_v1']:
        manifest=HERE.parent/name/'evidence_manifest.json';m=read(manifest)
        for p,h in m['files'].items():assert sha(p)==h,p
        preserved.append(dict(study=name,files=len(m['files']),manifest_sha256=sha(manifest)))
    for p,h in read(HERE/'owner_before_manifest.json').items():
        before=HERE/'owner_before'/Path(p).name;assert sha(before)==h
        text=''.join(difflib.unified_diff(before.read_text().splitlines(keepends=True),Path(p).read_text().splitlines(keepends=True),fromfile=str(before),tofile=p))
        (HERE/('scope_'+Path(p).stem+'.diff')).write_text(text)
    supports={}
    for p in [ROOT/'agent/src/quantlib/turtle_system2.md',ROOT/'agent/tests/test_cash_unit_journal_storage.py']:
        target=HERE/'post_result_support'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target);supports[str(p)]=sha(p)
    save(HERE/'scope_and_preservation.json',dict(prior_sealed_studies_unchanged=preserved,post_result_documentation_and_isolated_storage_checks=supports,no_post_result_financial_rule_changes=True,original_validation_and_audit_failures_retained=True))
    assert shutil.disk_usage(HERE).free>1024**3
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in {'evidence_manifest.json','seal.json'})
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files={str(p):sha(p)for p in files},logical_bytes=sum(p.stat().st_size for p in files),full_source_returns='UNKNOWN',goal_complete=False))
    for p,h in read(HERE/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    summary=dict(status='SEALED_SOURCE_UNKNOWN',files=len(files),logical_bytes=sum(p.stat().st_size for p in files),manifest_sha256=sha(HERE/'evidence_manifest.json'),predeclared_native_attempts=4,complete_baseline_accounts=2,UNKNOWN_source_attempts=2,actual_initial_benches=2,extra_validator_rejected_diagnostic=1,auxiliary_native_exception_replay=1,source_calendar_CAGR=None,source_max_drawdown=None,goal_complete=False,free_disk_bytes=shutil.disk_usage(HERE).free)
    save(HERE/'seal.json',summary);print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
