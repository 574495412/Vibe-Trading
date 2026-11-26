"""Seal source-attempt evidence only, retaining unknowns and unfinished semantics."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    target=HERE/'terminal_evidence_manifest.json';assert not target.exists()
    r=read(HERE/'terminal_audit.json');t=read(HERE/'runtime/terminal.json')
    assert subprocess.run(['ps','-p',str(t['pid'])],capture_output=True).returncode!=0
    assert t['status']=='complete'and t['unattempted']==0 and r['source_ready_records']==5861 and r['source_unknown_records']==368
    assert r['duplicate_new_request_URLs']==0 and r['unique_new_request_URLs']==10827 and r['source_lineage_conflicts']==[]
    assert r['partial_union_matching_source_rows']==3359 and r['ready_literal_hit_records_without_prior_review']==230
    assert sha(HERE/'audit_terminal.py')==r['audit_implementation_sha256']
    assert sha(r['terminal_path'])==r['terminal_sha256']
    for path,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(path)==h,path
    for path,h in read(HERE/'input_dependencies.json').items():assert sha(path)==h,path
    pointer=r['full_native_checkpoint_pointer'];assert sha(pointer['path'])==pointer['sha256']
    assert sha(r['current_partial_union_path'])==r['current_partial_union_sha256']
    assert sha(r['current_review_index_path'])==r['current_review_index_sha256']
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    manifest=dict(sealed_at=datetime.now(timezone.utc).isoformat(),files={str(p):sha(p)for p in files},
        original_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        input_dependencies=read(HERE/'input_dependencies.json'),original_collector_owners_unchanged=True,
        all_planned_source_attempts_complete=True,all_planned_source_attempts_audited=True,
        planned_issuer_records=6229,source_ready_records=5861,source_unknown_records=368,
        original_process_exit_observed=True,new_request_URLs=10827,duplicate_new_request_URLs=0,
        semantic_review_complete=False,continuous_original_account_news_coverage=False,
        historical_firstseen_certified=False,new_FA=0,new_accounts=0,new_benches=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    target.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print('SEALED_COMPLETED_SOURCE_ATTEMPTS',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
