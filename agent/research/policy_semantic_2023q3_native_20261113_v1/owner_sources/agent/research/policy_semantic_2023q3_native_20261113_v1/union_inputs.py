"""Prepare a partial multi-study source ledger for the owning native reader.

No score, account, trade or return calculation. Old artifact bytes are retained.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re

from backtest.loaders.issuer_policy_news import DOCUMENT_FIELDS, RELATION_FIELDS

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def canonical(document):
    matches=re.findall(r'\d{10}-\d{2}-\d{6}',document['event_id'])
    issuer=document['issuer_id'];symbol=document['symbol']
    if len(matches)!=1 or not re.fullmatch(r'cik:\d{10}',issuer)or not symbol or symbol=='*':
        raise ValueError('Exact CIK,accession,symbol binding required')
    accession=matches[0];key=issuer[4:]+'__'+accession+'__'+symbol
    if document['event_id']not in {accession,key}:
        raise ValueError('Conflicting original document identity')
    return key


def main():
    assert not(HERE/'union_documents.json').exists()
    protocol=read(HERE/'union_protocol.json')
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    documents={};bodies={};actual=[];scenario=[];index={};parents=[];unknown=0
    for name in protocol['studies']:
        directory=HERE.parent/name;current=directory==HERE
        manifest=directory/('preparation_manifest.json'if current else'evidence_manifest.json')
        for p,h in read(manifest)['files'].items():assert sha(p)==h,p
        remap={};study_docs=read(directory/'documents.json')
        for original in study_docs:
            key=canonical(original);doc={k:original[k]for k in DOCUMENT_FIELDS};doc['event_id']=key
            lookup=(key,doc['version_id']);remap[original['event_id']]=key
            if lookup in documents and documents[lookup]!=doc:raise ValueError('Conflicting canonical source version')
            documents[lookup]=doc
        for digest,path in read(directory/'source_receipt_paths.json').items():
            old=bodies.get(digest)
            if old and read(old).get('document_sha256')!=read(path).get('document_sha256'):
                raise ValueError('Conflicting source receipts')
            bodies[digest]=path
        for filename,destination in [('relations_actual_review.json',actual),('relations_counterfactual.json',scenario)]:
            for row in read(directory/filename):
                original_id=row['event_id'];copy={k:row[k]for k in RELATION_FIELDS};copy['event_id']=remap[original_id]
                copy['link_id']=name+'__'+copy['event_id']+'__'+row['link_id']
                doc=documents[(copy['event_id'],copy['version_id'])]
                assert (copy['symbol'],copy['issuer_id'])==(doc['symbol'],doc['issuer_id'])
                destination.append(copy)
        for review in read(directory/'reviews.json'):
            key=remap[review['event_id']];copy=dict(review,event_id=key,source_study=name)
            if key in index:raise ValueError('Overlapping semantic reviews require explicit version reconciliation')
            assert review['score']is None and review['polarity']is None
            index[key]=copy
        summary=read(directory/'annotation_summary.json')
        missing=summary.get('source_unknown_records',summary.get('original_input_unknowns_retained'))
        assert isinstance(missing,int);unknown+=missing
        parents.append(dict(study=name,manifest=str(manifest),manifest_sha256=sha(manifest),
                            document_symbol_rows=len(study_docs),original_source_unknown_records=missing,
                            reviewed_documents=summary.get('reviewed_sources',summary.get('reviewed'))))
    assert len(documents)==1768 and len(index)==len(actual)==len(scenario)==119 and unknown==184
    # Preserve all declared annotation types and both original annotation clocks.
    assert len({r['link_id']for r in actual})==len(actual)
    assert len({(r['event_id'],r['version_id'],r['known_at'])for r in scenario})==len(scenario)
    save('union_documents.json',list(documents.values()));save('union_relations_actual_review.json',actual)
    save('union_relations_counterfactual.json',scenario);save('union_source_receipt_paths.json',bodies)
    save('union_review_index.json',index)
    save('union_summary.json',dict(parents=parents,document_symbol_rows=len(documents),reviewed_documents=len(index),
         unreviewed_source_rows=len(documents)-len(index),original_source_unknown_records=unknown,
         relation_counts=dict(Counter(r['relation']for r in index.values())),
         canonical_identity='CIK+accession+symbol;old accession-only IDs remapped without changing originals',
         complete_original_account_window=False,continuous_news_coverage=False,new_FA=0,new_accounts=0,new_benches=0))
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    print('PARTIAL_UNION_PREPARED',read(HERE/'union_summary.json'),flush=True)


if __name__=='__main__':main()
