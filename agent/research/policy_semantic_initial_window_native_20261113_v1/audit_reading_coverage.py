"""Auxiliary reading coverage; native original visible text stays authoritative."""
from pathlib import Path
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')


def main():
    assert not(HERE/'reading_coverage_audit.json').exists()
    audit=[];complete=[]
    for name in ['policy_semantic_2022q1_native_20261113_v1','policy_semantic_2022q2_native_20261113_v1',HERE.name]:
        directory=HERE.parent/name
        manifest=read(directory/('preparation_manifest.json' if name==HERE.name else 'evidence_manifest.json'))
        for p,h in manifest['files'].items():assert sha(p)==h,p
        queue={q['accession']:q for q in read(directory/'review_queue.json')}
        for packet in read(directory/'reading_packets.json'):
            path=Path(queue[packet['accession']]['directory'])/'admission.json'
            proof=read(path);text=proof['visible_text']
            heading=re.search(r'\bItem\.?\s*8\.01\.?\s+Other (?:Events|Information|Items)\b',text,re.I)
            start=heading.start() if heading else 0
            next_heading=re.search(r'\bItem\.?\s*9\.01\.?\s+Financial Statements? and Exhibits?\b',text[start:],re.I)
            # For diagnosing old fragments only. New reading packets keep the
            # entire remaining document: no reference or heading can truncate.
            end=start+next_heading.start() if next_heading else len(text)
            spans=sorted((max(s['start'],start),min(s['end'],end)) for s in packet['sections']
                         if s['end']>start and s['start']<end)
            cursor=start;gaps=[]
            for left,right in spans:
                if left>cursor:gaps.append(dict(start=cursor,end=left,text=text[cursor:left]))
                cursor=max(cursor,right)
            if cursor<end:gaps.append(dict(start=cursor,end=end,text=text[cursor:end]))
            audit.append(dict(study=name,accession=packet['accession'],source_admission_sha256=sha(path),
                              source_sha256=proof['document_sha256'],heading_found=heading is not None,
                              omitted_characters=sum(x['end']-x['start']for x in gaps),gaps=gaps))
            if name==HERE.name:
                complete.append(dict(accession=packet['accession'],symbols=packet['symbols'],
                                     source_identity=packet['source_identity'],source_sha256=proof['document_sha256'],
                                     start=start,end=len(text),complete_remaining_document=text[start:],
                                     full_document_fallback=heading is None,all_hit_contexts=packet['all_hit_contexts']))
    prior=[x for x in audit if x['study']!=HERE.name]
    current=[x for x in audit if x['study']==HERE.name]
    assert len(prior)==41 and not any(x['omitted_characters']for x in prior)
    assert [(x['accession'],x['omitted_characters'])for x in current if x['omitted_characters']]==[('0001628280-23-001059',6400)]
    save('reading_coverage_audit.json',dict(records=audit,prior_41_sources_no_missing_Item8_content=True,
         current_omitted_source_count=1,current_omitted_characters=6400,raw_sources_changed=False,
         new_annotations_at_correction=0,complete_tail_instead_of_number_only_fragment_boundary=True))
    save('reading_packets_complete_tail.json',complete)
    print('READING_CORRECTION',len(prior),len(current),6400,flush=True)


if __name__=='__main__':main()
