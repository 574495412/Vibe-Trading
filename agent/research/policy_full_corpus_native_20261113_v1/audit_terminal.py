"""Audit the naturally completed source job, retaining semantic/coverage gaps."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    out=HERE/'terminal_audit.json';assert not out.exists()
    terminal=read(HERE/'runtime/terminal.json');progress=read(HERE/'runtime/progress.json');process=read(HERE/'runtime/process.json')
    observed=subprocess.run(['ps','-p',str(process['pid']),'-o','pid=,stat=,command='],capture_output=True,text=True)
    assert observed.returncode!=0,'Terminal audit requires observed absence of original process'
    assert terminal['status']=='complete'and terminal['stop_reason']is None and terminal['unattempted']==0
    assert terminal['attempted']==terminal['total']==progress['attempted']==6229 and terminal['pid']==process['pid']
    for name,key in [('implementation_freeze.json','owner_hashes'),('input_dependencies.json',None)]:
        mapping=read(HERE/name);mapping=mapping[key]if key else mapping
        for p,h in mapping.items():assert sha(p)==h,p
    pointer=read(HERE/'latest_checkpoint.json');assert sha(pointer['path'])==pointer['sha256']
    checked=read(pointer['path']);assert checked['committed_prefix_checked']==6229 and checked['collector_complete']and not checked['live_process_verified']
    chain=pointer;chain_nodes=source_files=0
    while chain:
        assert sha(chain['path'])==chain['sha256'];node=read(chain['path']);chain_nodes+=1
        for p,h in node['files'].items():assert sha(p)==h,p;source_files+=1
        chain=node.get('previous_checkpoint')
    manifest=read(HERE/'manifest.json');events=manifest['events'];assert len(events)==6229
    counts=Counter();reasons=Counter();statuses=Counter();new_urls=Counter();reuse=0;raw_bytes=0;keys=set();accessions=set();ready={};hits=set()
    for event in events:
        directory=HERE/'runtime/corpus'/(event['cik']+'__'+event['accession']);r=read(directory/'result.json')
        assert r['event']==event and r['completed_at'];counts[r['status']]+=1
        if 'reason'in r:reasons[r['reason']]+=1
        assert len(event['symbols'])==1;key=event['cik']+'__'+event['accession']+'__'+event['symbols'][0]
        assert key not in keys;keys.add(key);accessions.add(event['accession'])
        for p in directory.glob('*.receipt.json'):
            receipt=read(p);raw_bytes+=receipt['bytes']
            if receipt['new_HTTP']:
                assert receipt['url']not in manifest['sources'];new_urls[receipt['url']]+=1;statuses[str(receipt['status_code'])]+=1
                request=read(directory/(p.name.split('.')[0]+'.request.json'))
                assert request['url']==receipt['url']and request['maximum_attempts']==1
            else:
                assert manifest['sources'][receipt['url']]['state']=='reuse_successful_source';reuse+=1
        if r['status']=='primary_source_ready_for_semantic_review':
            proof=read(directory/'admission.json');assert proof['cik']==event['cik']and proof['document_sha256']==r['source_sha256']
            assert proof['policy_association_admitted']is False
            ready[key]=dict(content_sha256=proof['document_sha256'],source_url=event['source_url'],published_at=event['published_at'],available_at=event['modeled_available_at'])
            if read(directory/'review_hits.json')['hits']:hits.add(key)
    assert len(accessions)==6228 and dict(counts)==terminal['counts']==progress['counts']
    assert dict(reasons)==terminal['reasons']==progress['reasons']
    assert dict(statuses)==terminal['new_HTTP_status_counts']and reuse==terminal['successful_source_reuses']
    assert raw_bytes==terminal['raw_source_bytes']and max(new_urls.values())==1
    union=HERE.parent/'policy_semantic_2025q1_native_20261114_v1';documents=read(union/'union_documents.json');reviews=read(union/'union_review_index.json')
    conflicts=[];matched=set()
    for doc in documents:
        key=doc['event_id'];current=ready.get(key)
        if current is None:conflicts.append(dict(event_id=key,reason='old_union_source_not_ready_in_new_capture'));continue
        fields=['content_sha256','source_url','published_at','available_at']
        differences=[f for f in fields if doc[f]!=current[f]]
        if differences:conflicts.append(dict(event_id=key,fields=differences,old={f:doc[f]for f in differences},new={f:current[f]for f in differences}))
        else:matched.add(key)
    payload=dict(audited_at=datetime.now(timezone.utc).isoformat(),audit_implementation_sha256=sha(__file__),
        status='all_planned_source_attempts_terminal_and_full_checkpoint_verified',original_process_absence_verified=True,
        original_pid=process['pid'],terminal_path=str(HERE/'runtime/terminal.json'),terminal_sha256=sha(HERE/'runtime/terminal.json'),
        original_completed_at=terminal['completed_at'],planned_issuer_records=6229,global_unique_accessions=6228,
        source_ready_records=len(ready),source_unknown_records=counts['unknown'],unattempted=0,
        new_HTTP_request_count=sum(statuses.values()),unique_new_request_URLs=len(new_urls),duplicate_new_request_URLs=0,
        HTTP_status_counts=dict(statuses),successful_receipt_reuses=reuse,raw_captured_bytes=raw_bytes,
        full_native_checkpoint_pointer=pointer,checkpoint_chain_nodes=chain_nodes,closed_source_files_revalidated=source_files,
        source_ready_multi_filer_documents=checked['multi_filer_source_documents'],admitted_multi_filer_headers=terminal['multi_filer_headers_admitted'],
        literal_hit_source_records=len(hits),partial_union_document_rows=len(documents),partial_union_matching_source_rows=len(matched),
        prior_semantic_reviews=len(reviews),source_lineage_conflicts=conflicts,
        ready_literal_hit_records_without_prior_review=len(hits-set(reviews)),
        nonhit_sources_not_certified_no_news=True,continuous_original_account_news_coverage=False,
        full_semantic_review_complete=False,historical_firstseen_certified=False,
        current_partial_union_path=str(union/'union_documents.json'),current_partial_union_sha256=sha(union/'union_documents.json'),
        current_review_index_path=str(union/'union_review_index.json'),current_review_index_sha256=sha(union/'union_review_index.json'),
        new_FA=0,new_accounts=0,new_benches=0,goal_complete=False,orders=0,services_changed=False)
    out.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
    print('TERMINAL_SOURCE_AUDIT',{k:v for k,v in payload.items()if k in ['source_ready_records','source_unknown_records','literal_hit_source_records','ready_literal_hit_records_without_prior_review','partial_union_matching_source_rows','source_lineage_conflicts','unique_new_request_URLs','closed_source_files_revalidated']},flush=True)


if __name__=='__main__':main()
