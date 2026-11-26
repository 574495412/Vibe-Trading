"""Seal completed native input evidence without claiming factor/account success."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    target=HERE/'evidence_manifest.json';assert not target.exists()
    r=read(HERE/'results.json');u=read(HERE/'union_native_results.json');a=read(HERE/'union_lineage_audit.json')
    assert r['new_native_event_entry_calls']==418 and r['typed_direct_relationships']==10
    e=read(HERE/'episode_results.json')
    assert e['native_episode_entry_calls']==78 and e['company_clock_checks']==26
    assert e['actual_historical_episode_admissions']==0
    assert u['actual_native_reader_calls']==2394 and u['stock_decision_checks']==798
    assert u['document_symbol_rows']==3691 and u['reviewed_documents']==261 and u['reviewed_symbols']==133
    assert r['actual_historical_admissions']==u['actual_historical_annotation_admissions']==0
    assert r['new_factor_analysis_calls']==r['new_accounts']==r['new_benches']==0
    assert a['document_rows_checked']==3691 and a['annotation_rows_checked']==522 and a['review_rows_checked']==261
    for filename,h in a['verified_table_hashes'].items():assert sha(HERE/filename)==h,filename
    for name,key in [('preparation_manifest.json','files'),('implementation_freeze.json','owner_hashes'),('union_implementation_freeze.json','owner_hashes')]:
        for p,h in read(HERE/name)[key].items():assert sha(p)==h,p
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    for p,h in read(HERE/'union_protocol.json')['input_hashes'].items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for name in read(HERE/'union_protocol.json')['studies']:
        if name==HERE.name:continue
        for p,h in read(HERE.parent/name/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    test=read(HERE/'test_receipt_reused.json')
    assert test['passed']==45 and sha(test['original_log_path'])==test['log_sha256']
    for p,h in test['native_source_hashes'].items():assert sha(p)==h,p
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),
        union_dependencies=read(HERE/'union_protocol.json')['input_hashes'],
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        union_owner_hashes=read(HERE/'union_implementation_freeze.json')['owner_hashes'],
        new_reviewed_sources=19,new_direct_relationships=10,union_document_symbol_rows=3691,
        union_reviewed_documents=261,total_new_native_public_entry_calls=2890,
        union_stock_decision_checks=798,episode_company_clock_checks=26,
        new_tests=0,existing_tests_reused=45,native_implementations_unchanged=True,
        independent_full_field_lineage_verified=True,original_studies_unchanged=True,
        original_collector_owners_unchanged=True,full_collector_not_sealed=False,terminal_source_manifest_sha256=sha(collector/'terminal_evidence_manifest.json'),
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,
        goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    target.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('SEALED_2025Q2_NATIVE_INPUTS',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
