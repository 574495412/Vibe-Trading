"""Seal the source-admission checkpoint;never certify strategy or account returns."""
from pathlib import Path
import hashlib,json
import pandas as pd
H=Path(__file__).resolve().parent;ROOT=H.parents[2]

def read(p):return json.loads(Path(p).read_text())
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def main():
    assert not (H/'evidence_manifest.json').exists()
    cache={}
    def sha(p):
        p=Path(p);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return cache[key]
    result=read(H/'data_quality_result.json');source=read(H/'capture_repair_completion.json');original=read(H/'capture_completion.json');deps={}
    assert source['status']=='terminal' and source['coverage']['coverage_complete'] and source['coverage']['accepted_batches']==source['coverage']['expected_batches']==96
    assert result['metadata_rows']==result['unique_primary_records']==217128 and result['unique_provider_ids']==214453
    assert result['provider_id_duplicate_rows']==2675 and result['candidate_mention_rows']==4246 and result['candidate_article_records']==3132 and result['symbols_with_candidate_mentions']==308
    assert result['multiple_issuer_article_records']==829 and not result['news_factor_admitted'] and result['native_return_accounts_added']==0
    assert original['coverage']['accepted_batches']==75 and original['coverage']['expected_batches']==96
    assert '29 passed' in (H/'tests_v2.log').read_text()
    for p,v in read(H/'source_admission_correction_plan.json')['source_hashes'].items():assert sha(p)==v,p;deps[p]=v
    for p,v in read(H/'alias_source_hashes.json').items():assert sha(p)==v,p;deps[p]=v
    old={r['batch_at']:r for r in original['rows']};verified=0
    for row in source['rows']:
        assert sha(row['metadata_path'])==row['metadata_sha256'];prior=old[row['batch_at']]
        assert row['archive_sha256']==prior['archive_sha256']
        if prior['parse_status']!='ok':
            assert row['verification_http_status']==200 and row['verification_archive_sha256']==prior['archive_sha256'];verified+=1
    assert verified==21
    for name in ['model_source_review.json','model_vintage_result.json']:
        for receipt in read(H/name)['receipts']:
            assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256'];deps[receipt['path']]=receipt['sha256']
    assert all(all(w['same_lfs_object'] for w in m['weight_checks']) for m in read(H/'model_vintage_result.json')['results'])
    for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/backtest/loaders/gdelt_news.py',ROOT/'agent/backtest/loaders/_http.py',ROOT/'agent/tests/test_gdelt_news.py',ROOT/'agent/tests/test_http_streaming.py',ROOT/'agent/tests/test_host_throttle_memory.py',ROOT/'agent/src/skills/event-driven/SKILL.md']:
        deps[str(p)]=sha(p)
    files={str(p):sha(p) for p in sorted(H.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['evidence_manifest.json','seal.log']}
    save(H/'evidence_manifest.json',dict(files=files,dependencies=deps,source_admission_checkpoint_complete=True,complete_source_buckets=96,selected_metadata_records=217128,verified_refetched_identical_archives=21,tests_passed=29,historical_first_seen_certified=False,historical_name_continuity_validated=False,issuer_relevance_validated=False,complete_account_news_history=False,news_factor_admitted=False,new_sentiment_predictions=0,new_native_return_accounts=0,broader_goal_complete=False,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0,new_dividend_requests=0,old_failure_records_retained=True))
    print('SEALED_NEWS_SOURCE',len(files),'files',len(deps),'refs;96batches;217128records;29tests;no new return claim',flush=True)

if __name__=='__main__':main()
