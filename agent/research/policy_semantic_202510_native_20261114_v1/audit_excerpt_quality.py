"""Narrow supporting audit for repeated TOC/body Item8 labels; no classifier."""
from pathlib import Path
import hashlib,json,re

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'excerpt_quality_audit.json').exists()
    reviews=read(HERE/'union_review_index.json');docs={r['event_id']:r for r in read(HERE/'union_documents.json')}
    findings=[];hashes={}
    for event,review in reviews.items():
        cik,accession,symbol=event.split('__')
        source=PARENT/'runtime/corpus'/(cik+'__'+accession)/'admission.json'
        original=read(source);assert original['document_sha256']==docs[event]['content_sha256']
        text=original['visible_text'];hashes[str(source)]=sha(source)
        hits=list(re.finditer(r'Item\.?\s*8\.01\s*\.?\s*Other Events\.?',text,re.I))
        if len(hits)<2:continue
        start=hits[0].start()
        other=re.search(r'Item\.?\s*9\.01\s*\.?\s*Financial Statements',text[start:],re.I)
        end=start+other.start()if other else len(text)
        if end-hits[0].end()>=180:continue
        findings.append(dict(event_id=event,symbol=symbol,source_study=review['source_study'],relation=review['relation'],
            first_excerpt=text[start:end],first_excerpt_characters=end-start,later_Item8_offsets=[h.start()for h in hits[1:]],
            complete_primary_available=True,original_review_unchanged=True))
    assert len(reviews)==305 and len(findings)==1 and findings[0]['symbol']=='RSG.US'
    recovery=read(HERE/'reading_coverage_notes.json')['full_primary_additional_read']
    assert recovery['index']==12 and recovery['characters']==6320
    result=dict(reviewed_source_bodies_checked=len(reviews),narrow_repeated_label_short_excerpt_findings=findings,
                current_RSG_complete_primary_recovered=True,all_other_excerpts_certified_complete=False,
                scope='Only repeated OtherEvents labels whose first excerpt has under180characters beyond label;not general parser or semantic coverage certification',
                source_admission_file_hashes=hashes,original_files_changed=False,native_owners_changed=False,new_source_requests=0,new_FA=0,new_accounts=0,new_benches=0,goal_complete=False)
    (HERE/'excerpt_quality_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('NARROW_EXCERPT_AUDIT',len(reviews),len(findings),flush=True)

if __name__=='__main__':main()
