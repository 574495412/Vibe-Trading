"""Pin the verified partial input union; leave the live source corpus unsealed."""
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
    assert r['actual_native_event_reader_calls']==190 and r['typed_direct_relationships']==5
    assert u['actual_native_reader_calls']==768 and u['stock_decision_checks']==256
    assert u['document_symbol_rows']==1525 and u['reviewed_documents']==92
    assert r['actual_historical_review_admissions']==u['actual_historical_annotation_admissions']==0
    assert r['new_factor_analysis_calls']==r['new_accounts']==r['new_benches']==0
    assert a['document_rows_checked']==1525 and a['annotation_rows_checked']==184 and a['review_rows_checked']==92
    for name,h in a['verified_table_hashes'].items():assert sha(HERE/name)==h,name
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for p,h in read(HERE/'preparation_manifest.json')['files'].items():assert sha(p)==h,p
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    for p,h in read(HERE/'union_protocol.json')['input_hashes'].items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for name in read(HERE/'union_protocol.json')['studies']:
        if name==HERE.name:continue
        for p,h in read(HERE.parent/name/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    test=read(HERE/'test_receipt.json');assert sha(test['reused_from'])==test['log_sha256']
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),
        union_dependencies=read(HERE/'union_protocol.json')['input_hashes'],
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        new_reviewed_sources=10,new_typed_relationships=5,union_document_symbol_rows=1525,union_reviewed_documents=92,
        actual_new_native_input_reads=958,union_stock_decision_checks=256,independent_full_field_lineage_verified=True,
        original_studies_unchanged=True,original_collector_owners_unchanged=True,full_collector_not_sealed=True,
        prior_30_interface_tests_reused_not_new=True,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    target.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('SEALED_MAYJUNE_AND_PARTIAL_INPUT_UNION',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
