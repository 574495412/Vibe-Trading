"""Verify and seal the frozen macro response falsification and source probes."""
from pathlib import Path
import hashlib,sqlite3
import pandas as pd
from common import HERE,ROOT,read,save

def main():
    assert not (HERE/'evidence_manifest.json').exists()
    cache={}
    def sha(path):
        p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    dependencies={}
    def add(mapping):
        for p,h in mapping.items():assert sha(p)==h,p;dependencies[p]=h
    protocol=read(HERE/'protocol.json');result=read(HERE/'results.json');prep=read(HERE/'runtime/inputs_recent/prepared.json');out=HERE/'runtime/accounts_v1'
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes']);add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes']);add(read(out/'batch_manifest.json')['source_hashes'])
    assert result['native_attempts']==result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==8
    assert not result['failed_accounts'] and len(result['matched_baseline_checks'])==2 and result['isolated_artifacts_disabled']==9
    assert all(not a['meets_50_25'] for a in result['accounts'])
    assert not any(p['passed'] for p in result['predictive_gates'])
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    receipts=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(receipts)==21 and all(r['result']['status']=='ok' for r in receipts)
    assert '21 passed' in (HERE/'tests.log').read_text()
    # Verify all142 original archive bytes against their publication identities.
    available=read(HERE.parent/'bls_macro_state_repair_native_20261112_v1/capture_progress.json')['receipts']+read(HERE.parent/'macro_news_native_20261112_v1/fed_source_receipts.json')
    by_url={r['url']:r for r in available if r['status']==200}
    events=pd.read_csv(HERE/'runtime/inputs_recent/source_events.csv');assert len(events)==142
    for e in events.itertuples():
        r=by_url[e.source_url];assert r['sha256']==e.content_sha256;add({r['path']:r['sha256']})
    news=HERE.parent/'company_news_admission_20261112_v1';admission=read(news/'admission_result.json')
    assert admission['captured_article_metadata_rows']==3439 and admission['successful_historical_batches']==2 and not admission['admitted_as_factor_data']
    assert read(news/'field_correction_receipt.json')['before_any_factor_or_return_use'] and '6 passed' in (news/'tests.log').read_text()
    for r in read(news/'capture_receipts.json'):add({r['path']:r['sha256']})
    for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',ROOT/'agent/src/skills/event-driven/SKILL.md']:
        dependencies[str(p)]=sha(p)
    def inventory(root):return {str(p):sha(p) for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name!='evidence_manifest.json' and p!=HERE/'seal.log'}
    news_files=inventory(news);save(news/'evidence_manifest.json',dict(files=news_files,source_metadata_only=True,admitted_as_factor_data=False,prior_field_error_retained=True))
    files=inventory(HERE)
    save(HERE/'evidence_manifest.json',dict(files=files,dependencies=dependencies,news_evidence_manifest=str(news/'evidence_manifest.json'),news_evidence_sha256=sha(news/'evidence_manifest.json'),checkpoint_complete=True,broader_goal_complete=False,native_factor_analysis_calls=21,actual_complete_native_accounts=8,actual_initial_bench_rows=8,exact_original_baseline_replicas=2,disabled_isolated_artifacts=9,macro_publications=142,verified_original_source_bytes=142,predictive_gate=False,candidate_rejected=True,tests_passed=21,news_source_tests_passed=6,new_news_archive_probes=3,new_source_document_captures=1,new_market_requests=0,new_dividend_requests=0,orders_submitted=0,services_changed=0,independent_oos=False,production_eligible=False))
    print('SEALED',len(files),'files',len(dependencies),'dependencies;8 native benches;21 diagnostics;142 original archives;goal incomplete',flush=True)

if __name__=='__main__':main()
