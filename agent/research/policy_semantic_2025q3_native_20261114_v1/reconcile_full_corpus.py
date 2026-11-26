"""Reconcile current reviews against the sealed full collector, without mutation."""
from pathlib import Path
import hashlib
import json
from collections import Counter

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'full_source_reconciliation.json').exists()
    manifest=read(PARENT/'terminal_evidence_manifest.json')
    assert sha(PARENT/'terminal_evidence_manifest.json')=='32565ec4993b24f9776d7bce7a9326da21236f435ca49d446e136ecbf69d90bc'
    for path,digest in manifest['files'].items():assert sha(path)==digest,path
    reviews=read(HERE/'union_review_index.json');known={};hits={};counts=Counter()
    for event in read(PARENT/'manifest.json')['events']:
        directory=PARENT/'runtime/corpus'/(event['cik']+'__'+event['accession'])
        result=read(directory/'result.json');counts[result['status']]+=1
        if result['status']!='primary_source_ready_for_semantic_review':continue
        for symbol in event['symbols']:
            key=event['cik']+'__'+event['accession']+'__'+symbol
            known[key]=(event,result)
            if read(directory/'review_hits.json')['hits']:hits[key]=(event,result)
    assert len(reviews)==292
    for key,review in reviews.items():
        assert key in known and key in hits,key
        event,result=known[key]
        assert review['issuer_id']=='cik:'+event['cik']and review['symbol']in event['symbols']
        assert review['content_sha256']==result['source_sha256']
        assert review['model_availability_assumption']==event['modeled_available_at']
        original=next(d for d in read(HERE/'union_documents.json')if d['event_id']==key)
        assert original['source_url']==event['source_url']and original['published_at']==event['published_at']
    output=dict(parent_terminal_manifest_sha256=sha(PARENT/'terminal_evidence_manifest.json'),all_parent_manifest_files_reverified=len(manifest['files']),collector_status_counts=dict(counts),full_ready_issuer_records=len(known),full_literal_hit_issuer_records=len(hits),union_reviews_matched_to_identical_full_source=len(reviews),remaining_full_literal_hit_records_unreviewed=len(set(hits)-set(reviews)),nonhit_source_records_not_certified_no_news=len(set(known)-set(hits)),old_sealed_terminal_audit_unchanged=True,full_news_coverage=False,historical_semantic_processing_certified=False,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False)
    (HERE/'full_source_reconciliation.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('CURRENT_FULL_SOURCE_RECONCILIATION',output,flush=True)

if __name__=='__main__':main()
