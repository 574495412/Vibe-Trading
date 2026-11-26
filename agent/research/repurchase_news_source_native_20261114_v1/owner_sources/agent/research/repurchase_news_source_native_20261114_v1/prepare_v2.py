"""Freeze a bounded common-stock authorization source inventory before labels."""
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
import hashlib,json,re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert (HERE/'protocol.json').exists()
    manifest=read(PARENT/'terminal_evidence_manifest.json')
    assert sha(PARENT/'terminal_evidence_manifest.json')=='32565ec4993b24f9776d7bce7a9326da21236f435ca49d446e136ecbf69d90bc'
    assert read(PARENT/'runtime/terminal.json')['status']=='complete'
    # A retrieval cue is not an authorization, issuer binding or trade signal.
    patterns=dict(authority=r'\b(?:board(?:\s+of\s+directors)?|directors)\b',
        action=r'\b(?:authoriz\w*|approv\w*)\b',repurchase=r'\brepurchas\w*\b|\bbuy[ -]?backs?\b',
        security=r'\b(?:common\s+(?:stock|shares)|ordinary\s+shares|class\s+[ab]\s+(?:common\s+)?(?:stock|shares))\b')
    assert read(HERE/'protocol.json')['pattern']==patterns
    dependencies={str(PARENT/'manifest.json'):sha(PARENT/'manifest.json'),str(PARENT/'terminal_evidence_manifest.json'):sha(PARENT/'terminal_evidence_manifest.json')}
    queue=[];counts=Counter();inventory=[]
    for event in read(PARENT/'manifest.json')['events']:
        directory=PARENT/'runtime/corpus'/(event['cik']+'__'+event['accession'])
        result=read(directory/'result.json');assert result['event']==event
        dependencies[str(directory/'result.json')]=sha(directory/'result.json')
        assert dependencies[str(directory/'result.json')]==manifest['files'][str(directory/'result.json')]
        counts[result['status']]+=1
        if result['status']!='primary_source_ready_for_semantic_review':
            inventory.append(dict(cik=event['cik'],accession=event['accession'],symbols=event['symbols'],source_status=result['status'],literal_candidate=False,reason='source_unknown'));continue
        path=directory/'admission.json';admission=read(path)
        dependencies[str(path)]=sha(path);assert dependencies[str(path)]==manifest['files'][str(path)]
        assert admission['document_sha256']==result['source_sha256']
        text=admission['visible_text'];matches=[]
        for m in re.finditer(patterns['repurchase'],text,re.I):
            start=max(0,m.start()-600);end=min(len(text),m.end()+600);context=text[start:end]
            if all(re.search(patterns[k],context,re.I)for k in ['authority','action','security']):
                matches.append(dict(literal_start=m.start(),literal_end=m.end(),context_start=start,context_end=end,context=context))
        entry=dict(cik=event['cik'],accession=event['accession'],symbols=event['symbols'],source_status=result['status'],literal_candidate=bool(matches),match_count=len(matches),filing_date=event['filing_date'])
        inventory.append(entry)
        if matches:
            queue.append(dict(**entry,source_url=admission['source_url'],content_sha256=admission['document_sha256'],published_at=admission['published_at'],modeled_available_at=admission['modeled_available_at'],filer_name=admission['filer_name'],source_multiple_filers=admission['source_has_multiple_filers'],admission_path=str(path),matches=matches))
    save('inventory.json',inventory);save('review_queue.json',queue);save('input_dependencies.json',dependencies)
    save('inventory_results.json',dict(source_rows=len(inventory),source_statuses=dict(counts),literal_candidate_documents=len(queue),literal_candidate_contexts=sum(q['match_count']for q in inventory if q.get('literal_candidate')),literal_candidate_issuers=len({q['cik']for q in queue}),confirmed_authorizations=0,semantic_review_complete=False,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('INVENTORY_CLOSED',len(inventory),'literal candidates',len(queue),'contexts',sum(len(q['matches'])for q in queue),flush=True)
if __name__=='__main__':main()
