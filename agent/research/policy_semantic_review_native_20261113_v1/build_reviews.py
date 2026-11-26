"""Encode complete source review, without polarity, prices or account evidence."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'policy_primary_corpus_native_20261113_v1'


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


# Explicit review decisions for every frozen hit document. Selection is not a
# learned keyword classifier and must not be extrapolated to unseen sources.
DECISIONS={
 '0001104659-23-106153':('transaction_condition','mention_only',None,'DISH Network Corporation',None,None),
 '0001193125-23-253111':('general_risk_language','mention_only',None,'The J. M. Smucker Company',None,None),
 '0000950103-23-014885':('transaction_condition','mention_only',None,'Exxon Mobil Corporation',None,None),
 '0001104659-23-108447':('general_risk_language','mention_only',None,'Norwegian Cruise Line Holdings Ltd.',None,None),
 '0001193125-23-256165':('general_risk_language','mention_only',None,'The J. M. Smucker Company',None,None),
 '0001045810-23-000217':('export_license_rule','named_affected_product','NVDA_export_rule_202310','NVIDIA Corporation',r'The Interim Final Rule amends ECCN.*?new licensing requirement\.',r'Given the strength of demand.*?financial results\.'),
 '0001104659-23-110113':('general_risk_language','mention_only',None,'Norwegian Cruise Line Holdings Ltd.',None,None),
 '0000950142-23-002670':('transaction_condition','mention_only',None,'Chevron Corporation',None,None),
 '0001045810-23-000221':('export_license_effective_timing','named_affected_product','NVDA_export_rule_202310','NVIDIA Corporation',r'On October 23, 2023, the United States Government.*?L40S products\.',r'Given the strength of demand.*?financial results\.'),
 '0001178913-23-003504':('address_only','mention_only',None,'SolarEdge Technologies, Inc.',None,None),
 '0000009389-23-000043':('regulatory_second_request','direct_policy_subject','BALL_BAE_DOJ_second_request_20231103','Ball Corporation',r'On November 3, 2023, Ball.*?Department of Justice \(the “DOJ”\)\.',r'As previously disclosed, the Transaction is projected.*?specified in the Agreement\.'),
 '0001140361-23-051586':('regulatory_second_request','direct_policy_subject','TPR_Capri_FTC_second_request_20231103','Tapestry, Inc.',r'On November 3, 2023, the Company and Capri.*?review of the Transaction\.',r'The Company continues to expect.*?specified in the Merger Agreement\.'),
 '0001104659-23-121269':('general_risk_language','mention_only',None,'Howmet Aerospace Inc.',None,None),
 '0001601712-23-000314':('transaction_condition','mention_only',None,'Synchrony Financial',None,None),
 '0001193125-23-288884':('regulatory_second_request','direct_policy_subject','XOM_PXD_FTC_second_request_20231204','Pioneer Natural Resources Company',r'On December 4, 2023, Pioneer and ExxonMobil.*?review of the Merger\.',r'Completion of the Merger remains subject.*?Merger Agreement\.'),
 '0000950103-23-017257':('regulatory_second_request','direct_policy_subject','XOM_PXD_FTC_second_request_20231204','Exxon Mobil Corporation',r'On December 4, 2023, the Company and Pioneer.*?review of the Merger\.',r'Completion of the Merger remains subject.*?Merger Agreement\.'),
 '0001193125-23-291209':('regulatory_second_request','direct_policy_subject','CVX_HES_FTC_second_request_20231207','Hess Corporation',r'On December 7, 2023, Hess and Chevron.*?from the FTC\.',r'Issuance of the Second Request extends.*?closing of the Merger\.'),
 '0000950142-23-002919':('regulatory_second_request','direct_policy_subject','CVX_HES_FTC_second_request_20231207','Chevron Corporation',r'On December 7, 2023, Chevron and Hess.*?review of the Merger\.',r'Issuance of the Second Request extends.*?sooner by the FTC\.'),
 '0000875320-23-000054':('regulatory_product_approval','named_affected_product','VRTX_CASGEVY_FDA_20231208','Vertex Pharmaceuticals Incorporated',r'On December 8, 2023, the U\.S\. Food and Drug Administration approved CASGEVY.*?\)\.',r'CASGEVY is an autologous.*?crises\.'),
 '0000796343-23-000252':('regulatory_consent_negotiations','direct_policy_subject','ADBE_FTC_consent_negotiations_202311','Adobe Inc.',r'In November 2023, the FTC staff asserted.*?could be reached\.',r'The defense or resolution of this matter.*?operations\.'),
 '0001104659-23-128502':('regulatory_agreement_in_principle','direct_policy_subject','CMI_emissions_agreement_in_principle_20231222','Cummins Inc.',r'On December 22, 2023, Cummins Inc\..*?\(collectively, the “Agreement in Principle”\)\.',r'The settlements contemplated.*?judicial approvals\.'),
}


def match(pattern,text):
    matches=list(re.finditer(pattern,text,re.I))
    assert len(matches)==1,(pattern,len(matches))
    return matches[0].group()


def main():
    assert not (HERE/'reviews.json').exists(),'Do not overwrite completed annotation'
    protocol=read(HERE/'protocol.json')
    assert sha(PARENT/'evidence_manifest.json')==protocol['source_manifest_sha256']
    queue=read(PARENT/'review_queue.json');assert {r['accession']for r in queue}==set(DECISIONS)
    documents=[];sources={};paths={}
    for directory in sorted((PARENT/'runtime/corpus').iterdir()):
        if not(directory/'admission.json').exists():continue
        admission=read(directory/'admission.json');event=read(directory/'result.json')['event']
        assert len(event['symbols'])==1
        digest=admission['document_sha256'];sources[digest]=str(directory/'primary.receipt.json')
        paths[event['accession']]=directory
        documents.append(dict(event_id=event['accession'],version_id=digest[:16],symbol=event['symbols'][0],
                              issuer_id='cik:'+event['cik'],published_at=admission['published_at'],
                              available_at=admission['modeled_available_at'],source_url=event['source_url'],content_sha256=digest))
    docs={d['event_id']:d for d in documents};reviews=[];scenario=[];actual=[]
    review_time=datetime.now(timezone.utc).isoformat()
    for item in queue:
        accession=item['accession'];kind,relation,episode,identity,pattern,qualifier=DECISIONS[accession]
        proof=read(paths[accession]/'admission.json');text=proof['visible_text'];doc=docs[accession]
        name=re.search(re.escape(identity),text,re.I)
        assert name is not None,(accession,identity)
        evidence=match(pattern,text)if pattern else item['hits'][0]['context']
        qualification=match(qualifier,text)if qualifier else None
        if evidence not in text or (qualification and qualification not in text):raise AssertionError('Exact spans required')
        review=dict(event_id=accession,symbol=doc['symbol'],issuer_id=doc['issuer_id'],version_id=doc['version_id'],
                    content_sha256=doc['content_sha256'],event_role=kind,relation=relation,episode_id=episode,
                    identity_evidence=name.group(),relation_evidence=evidence,qualification_evidence=qualification,
                    actual_reviewed_at=review_time,model_availability_assumption=doc['available_at'],
                    historical_semantic_processing_certified=False,polarity=None,score=None,
                    meaning='Published issuer statement only;no economic surprise,market outcome or complete news absence inferred')
        reviews.append(review)
        base=dict(link_id=accession+'__source_review',event_id=accession,version_id=doc['version_id'],symbol=doc['symbol'],
                  issuer_id=doc['issuer_id'],relation=relation,identity_evidence=name.group(),relation_evidence=evidence)
        scenario.append(dict(**base,known_at=doc['available_at'],review_method='Retrospective source review;counterfactual acceptance+1h processing,NOT observed historical review'))
        actual.append(dict(**base,known_at=review_time,review_method='Actual retrospective source review at recorded current UTC time'))
    save(HERE/'documents.json',documents);save(HERE/'source_receipt_paths.json',sources)
    save(HERE/'reviews.json',reviews);save(HERE/'relations_counterfactual.json',scenario);save(HERE/'relations_actual_review.json',actual)
    save(HERE/'annotation_summary.json',dict(documents=len(documents),reviewed=len(reviews),
         role_counts=dict(Counter(r['event_role']for r in reviews)),direct_source_relationships=sum(r['episode_id']is not None for r in reviews),
         unique_direct_episodes=len({r['episode_id']for r in reviews if r['episode_id']}),
         earlier_NVDA_relations_reused=2,new_source_explicit_relationships=9,nonhit_documents_still_unreviewed=len(documents)-len(reviews),
         original_input_unknowns_retained=52,polarity_assigned=False,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
