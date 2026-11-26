"""Pin completed source/clock evidence, without sealing the live collector."""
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
    destination=HERE/'evidence_manifest.json';assert not destination.exists()
    r=read(HERE/'results.json');assert r['actual_native_event_reader_calls']==362 and r['typed_direct_relationships']==8
    assert r['actual_historical_review_admissions']==r['new_factor_analysis_calls']==r['new_accounts']==r['new_benches']==0
    assert r['original_stock_decision_checks']==34 and r['document_clock_checks']==80
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for p,h in read(HERE/'preparation_manifest.json')['files'].items():assert sha(p)==h,p
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for name in ['policy_semantic_2022q1_native_20261113_v1','policy_semantic_2022q2_native_20261113_v1']:
        for p,h in read(HERE.parent/name/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    a=read(HERE/'reading_coverage_audit.json');assert a['prior_41_sources_no_missing_Item8_content']
    assert a['current_omitted_source_count']==1 and a['current_omitted_characters']==6400 and a['new_annotations_at_correction']==0
    test=read(HERE/'test_receipt.json');assert sha(test['reused_from'])==test['log_sha256']
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=destination and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        source_records=423,source_ready_records=392,unknown=31,reviewed_literal_hit_sources=20,typed_direct_relationships=8,
        actual_native_event_reader_calls=362,original_stock_decision_checks=34,reading_fragment_technical_failure_retained=True,
        previous_41_source_reading_coverage_verified=True,prior_30_interface_tests_reused_not_new=True,
        full_collector_not_sealed=True,firstseen_certified=False,semantic_classifier_certified=False,
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    destination.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('SEALED_INITIAL_NEWS_INPUTS',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
