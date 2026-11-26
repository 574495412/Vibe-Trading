"""Pin a closed-quarter review without sealing the live full-source corpus."""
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
    result=read(HERE/'results.json');assert result['typed_direct_source_relationships']==15 and result['actual_historical_annotation_admissions']==0
    assert result['actual_native_event_reader_calls']==370 and result['original_policy_comparator_calls']==84
    assert result['new_accounts']==result['new_benches']==result['new_factor_analysis_calls']==0
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    for p,h in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    collector=ROOT/'agent/research/policy_full_corpus_native_20261113_v1'
    for p,h in read(collector/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    assert '30 passed' in (HERE/'tests.log').read_text()
    assert 'FutureWarning' not in (HERE/'verify_native.log').read_text()
    extra=[ROOT/'agent/backtest/loaders/issuer_event_news.md']
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and p!=destination and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],
        additional_documentation_hashes={str(p):sha(p)for p in extra},local_native_extension=True,
        full_collector_not_sealed_by_this_study=True,source_records=335,source_ready=314,unknown=21,
        reviewed_sources=22,typed_direct_relationships=15,original_policy_contract_unchanged=True,
        tests_passed=30,final_pass_native_input_calls=454,cumulative_native_input_calls=908,
        semantic_model_certified=False,firstseen_certified=False,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    destination.write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
    print('SEALED_TYPED_SOURCE_REVIEW',len(files),sum(p.stat().st_size for p in files),flush=True)


if __name__=='__main__':main()
