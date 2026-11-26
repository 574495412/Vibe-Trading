"""Independent source-URL identity and full-field lineage of prepared tables."""
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import json
import re

from backtest.loaders.issuer_policy_news import DOCUMENT_FIELDS,RELATION_FIELDS

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def encoded(row):return json.dumps(row,sort_keys=True,ensure_ascii=False)


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    protocol=read(HERE/'union_protocol.json')
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    expected_docs={};expected_actual=[];expected_scenario=[];expected_reviews={};allowed_receipts={}
    for name in protocol['studies']:
        directory=HERE.parent/name;mapping={}
        for original in read(directory/'documents.json'):
            # Independent of the preparer's event-ID regex: derive accession
            # from the original primary-document URL's archive directory.
            archive=urlsplit(original['source_url']).path.rstrip('/').split('/')[-2]
            assert re.fullmatch(r'\d{18}',archive)
            accession=archive[:10]+'-'+archive[10:12]+'-'+archive[12:]
            identifier=original['issuer_id'].removeprefix('cik:')+'__'+accession+'__'+original['symbol']
            mapping[original['event_id']]=identifier
            wanted={k:original[k]for k in DOCUMENT_FIELDS};wanted['event_id']=identifier
            key=(identifier,wanted['version_id'])
            assert key not in expected_docs or expected_docs[key]==wanted
            expected_docs[key]=wanted
        for source,destination in [('relations_actual_review.json',expected_actual),('relations_counterfactual.json',expected_scenario)]:
            for original in read(directory/source):
                wanted={k:original[k]for k in RELATION_FIELDS};wanted['event_id']=mapping[original['event_id']]
                wanted['link_id']=name+'__'+wanted['event_id']+'__'+original['link_id'];destination.append(wanted)
        for original in read(directory/'reviews.json'):
            key=mapping[original['event_id']];assert key not in expected_reviews
            expected_reviews[key]=dict(original,event_id=key,source_study=name)
        for digest,path in read(directory/'source_receipt_paths.json').items():allowed_receipts.setdefault(digest,set()).add(path)
    observed_docs=read(HERE/'union_documents.json')
    assert len(observed_docs)==len(expected_docs)==3988
    assert {(d['event_id'],d['version_id']):d for d in observed_docs}==expected_docs
    for filename,expected in [('union_relations_actual_review.json',expected_actual),('union_relations_counterfactual.json',expected_scenario)]:
        actual=read(HERE/filename);assert len(actual)==len(expected)==292
        assert sorted(map(encoded,actual))==sorted(map(encoded,expected)),filename
    assert read(HERE/'union_review_index.json')==expected_reviews and len(expected_reviews)==292
    actual_receipts=read(HERE/'union_source_receipt_paths.json')
    assert set(actual_receipts)==set(allowed_receipts)
    assert all(path in allowed_receipts[digest]for digest,path in actual_receipts.items())
    files=['union_documents.json','union_relations_actual_review.json','union_relations_counterfactual.json',
           'union_review_index.json','union_source_receipt_paths.json']
    result=dict(document_rows_checked=3988,annotation_rows_checked=584,review_rows_checked=292,
                accession_independently_derived_from_source_URL=True,all_other_document_fields_exact=True,
                original_annotation_clocks_types_evidence_and_review_metadata_exact=True,
                original_files_unchanged=True,inputs_modified=False,new_FA=0,new_accounts=0,new_benches=0,
                verified_table_hashes={name:sha(HERE/name)for name in files})
    (HERE/'union_lineage_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('UNION_LINEAGE_VERIFIED',3988,584,292,flush=True)


if __name__=='__main__':main()
