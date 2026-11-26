"""Freeze a complete quarter of already sealed sources before reading labels."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.parent / 'policy_full_corpus_native_20261113_v1'

def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, value):
    (HERE/name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')

def main():
    assert not (HERE/'protocol.json').exists(), 'Do not overwrite frozen preparation'
    for p,h in read(PARENT/'implementation_freeze.json')['owner_hashes'].items():
        assert sha(p)==h,p
    terminal_manifest=read(PARENT/'terminal_evidence_manifest.json')
    terminal=read(PARENT/'runtime/terminal.json')
    assert terminal['status']=='complete' and terminal['unattempted']==0
    assert terminal_manifest['all_planned_source_attempts_audited']
    assert sha(PARENT/'terminal_evidence_manifest.json')=='32565ec4993b24f9776d7bce7a9326da21236f435ca49d446e136ecbf69d90bc'
    events=[e for e in read(PARENT/'manifest.json')['events'] if '2025-10-01'<=e['filing_date']<='2025-12-31']
    assert events
    deps={str(PARENT/n):sha(PARENT/n)for n in ['manifest.json','terminal_evidence_manifest.json','terminal_audit.json','runtime/terminal.json']}
    docs,queue,packets,unknown,bodies=[],[],[],[],{}
    counts=Counter()
    for event in events:
        directory=PARENT/'runtime/corpus'/(event['cik']+'__'+event['accession'])
        result=read(directory/'result.json')
        assert result['event']==event and result.get('completed_at')
        for p in directory.iterdir():
            if p.is_file():
                digest=sha(p);assert terminal_manifest['files'].get(str(p))==digest,p
                deps[str(p)]=digest
        counts[result['status']]+=1
        if result['status']!='primary_source_ready_for_semantic_review':
            unknown.append(result);continue
        admission=read(directory/'admission.json');digest=admission['document_sha256']
        assert digest==result['source_sha256'] and len(event['symbols'])==1
        bodies[digest]=str(directory/'primary.receipt.json');symbol=event['symbols'][0]
        docs.append(dict(event_id=event['cik']+'__'+event['accession']+'__'+symbol,accession=event['accession'],version_id=digest[:16],symbol=symbol,issuer_id='cik:'+event['cik'],published_at=event['published_at'],available_at=event['modeled_available_at'],source_url=event['source_url'],content_sha256=digest))
        hits=read(directory/'review_hits.json')['hits']
        if not hits:continue
        queue.append(dict(cik=event['cik'],accession=event['accession'],symbols=event['symbols'],directory=str(directory),hits=hits))
        text=admission['visible_text'];m=re.search(r'Item\.?\s*8\.01\s*\.?\s*Other Events\.?',text,re.I)
        start=m.start()if m else 0
        end_match=re.search(r'Item\.?\s*9\.01\s*\.?\s*Financial Statements',text[start:],re.I)
        end=start+end_match.start()if end_match else len(text);excerpt=text[start:end]
        packets.append(dict(accession=event['accession'],symbols=event['symbols'],source_sha256=digest,full_document_fallback=m is None,review_start=start,review_end=end,review_Item8_text=excerpt,full_remaining_text=text[start:],hit_contexts_not_contained_in_review_text=[h['context']for h in hits if h['context']not in excerpt]))
    for name,value in [('events',events),('documents',docs),('source_receipt_paths',bodies),('unknown_sources',unknown),('review_queue',queue),('reading_packets',packets),('input_dependencies',deps)]:save(name+'.json',value)
    save('protocol.json',dict(study=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before manual semantic classification; no prices or return labels',scope='All2025Oct1-Dec31 calendar records; every literal-hit document must be reviewed',source_event_records=len(events),source_ready_records=len(docs),source_unknown_records=len(unknown),review_source_documents=len(queue),nonhit_source_records_unreviewed=len(docs)-len(queue),review_policy='Complete visible Item8.01 plus all outside hit contexts; exact issuer relationship and all operative qualifications; unresolved binding UNKNOWN',clock_policy='Actual review timestamp; acceptance+1h separately counterfactual only',native_owner_hashes={str(ROOT/p):sha(ROOT/p)for p in ['agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_policy_news.py','agent/backtest/loaders/issuer_event_episodes.py']},new_source_requests=0,new_market_requests=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    save('preparation_manifest.json',dict(files={str(p):sha(p)for p in HERE.iterdir()if p.is_file()}))
    print('FROZEN',dict(counts),'review',len(queue),'source_files',len(deps),flush=True)

if __name__=='__main__':main()
