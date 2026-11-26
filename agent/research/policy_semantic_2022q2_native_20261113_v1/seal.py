"""Seal a source-quarter review; do not seal the live full-history collector."""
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
    r=read(HERE/'results.json')
    assert r['actual_native_event_reader_calls']==247 and r['typed_direct_relationships']==5
    assert r['actual_historical_review_admissions']==r['new_accounts']==r['new_benches']==r['new_factor_analysis_calls']==0
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    collector=HERE.parent/'policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    prior=HERE.parent/'policy_semantic_2022q1_native_20261113_v1'
    for p,h in read(prior/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    test=read(HERE/'test_receipt.json');assert sha(test['reused_from'])==test['log_sha256']
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=destination and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        source_records=341,source_ready_records=310,source_unknown_records=31,reviewed_literal_hit_sources=19,
        typed_direct_relationships=5,mention_only_sources=13,relationship_unknown_sources=1,
        actual_native_event_reader_calls=247,prior_30_tests_reused_not_new=True,full_collector_not_sealed=True,
        firstseen_certified=False,semantic_classifier_certified=False,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    destination.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('SEALED_Q2_TYPED_SOURCE_REVIEW',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
