"""Freeze fourteen source scopes before new native union input queries."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'policy_semantic_2025q3_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'union_protocol.json').exists()
    old=read(PREVIOUS/'union_protocol.json');studies=old['studies']+[HERE.name]
    dependencies={};reviewed={}
    for name in studies:
        directory=HERE.parent/name
        manifest=directory/('preparation_manifest.json'if directory==HERE else'evidence_manifest.json')
        for p,h in read(manifest)['files'].items():assert sha(p)==h,p
        for name in ['documents.json','relations_actual_review.json','relations_counterfactual.json','source_receipt_paths.json','reviews.json','annotation_summary.json']:
            p=directory/name;dependencies[str(p)]=sha(p)
        dependencies[str(manifest)]=sha(manifest)
        source_docs=read(directory/'documents.json')
        for r in read(directory/'reviews.json'):
            d=next(d for d in source_docs if d['event_id']==r['event_id'] and d['version_id']==r['version_id'])
            compact=urlsplit(d['source_url']).path.rstrip('/').split('/')[-2]
            assert len(compact)==18 and compact.isdigit()
            key=(r['issuer_id'],compact,r['symbol']);assert key not in reviewed;reviewed[key]=r
    assert len(studies)==14 and len(reviewed)==305
    output=dict(frozen_at=datetime.now(timezone.utc).isoformat(),scope='Fourteen partial source scopes;October calendar subset;not full Q4 review',studies=studies,input_hashes=dependencies,
                reviewed_symbols=len({r['symbol']for r in reviewed.values()}),native_query_original_decisions=old['native_query_original_decisions']+['2025-10-31'],
                canonical_identity='CIK+accession+symbol',new_market_requests=0,new_source_requests=0,new_FA=0,new_accounts=0,new_benches=0,goal_complete=False)
    (HERE/'union_protocol.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    print('UNION_PROTOCOL_FROZEN',len(studies),len(reviewed),output['reviewed_symbols'],flush=True)

if __name__=='__main__':main()
