"""Explicit retrospective source decisions; no text classifier or price input."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib
import json
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x):(HERE/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def d(role,relation,episode,identity,evidence=None,qualification=None,note=''):
    return dict(role=role,relation=relation,episode=episode,identity=identity,evidence=evidence,qualification=qualification,note=note)


DECISIONS={
 '0001193125-23-133302':d('transaction_condition','mention_only',None,r'Darden Restaurants, Inc\.'),
 '0001178913-23-001763':d('ITC_related_private_settlement','direct_business_subject','SEDG_Ampt_private_settlement_202305',r'SolarEdge Technologies, Inc\.',r'On May 9, 2023, Ampt and the Company entered into a settlement agreement.*?intellectual property\.',r'the parties agreed to dismiss all proceedings related to the complaints',note='Private parties agreed to settle and dismiss;not a new ITC ruling or geopolitical impact. Keyword hit was an address,which alone would not establish any relationship'),
 '0001193125-23-144089':d('HSR_notifications_filed','direct_policy_subject','PFE_Seagen_antitrust_2023',r'Pfizer Inc\.',r'On May 12, 2023, Pfizer and Seagen filed.*?Federal Trade Commission\.',r'if Pfizer and Seagen refer the Merger.*?closing of the Merger\.',note='Actual issuer notifications,not antitrust clearance,EC jurisdiction or completed acquisition;publication clock not backdated to filing occurrence'),
 '0001193125-23-144039':d('transaction_condition','mention_only',None,r'ONEOK, Inc\.'),
 '0000764180-23-000089':d('completed_acquisition_of_authorized_product_portfolio','direct_business_subject','MO_NJOY_regulated_portfolio_2023',r'Altria Group, Inc\.',r'As a result of the Merger, we gained full global ownership.*?\(“FDA”\)\.',r'We may be obligated to pay up to \$500 million.*?certain NJOY products\.',note='Newly acquired ownership of an existing FDA-authorized product portfolio;not a new FDA authorization. Future approvals and payments remain contingent;no account-action input extracted'),
 '0001193125-23-160316':d('revised_stipulated_TRO_granted','direct_policy_subject','AMGN_Horizon_FTC_2023',r'Amgen Inc\.',r'On June 2, 2023, the court issued an order granting the Revised Stipulated TRO\.',r'Amgen expects that the schedule set by the court.*?preliminary injunction\.',note='Temporary restriction extension,not a final judgment;May complaint and initial TRO are earlier context,not June source availability. Same issuer story as January Second Request'),
 '0001140361-23-028791':d('general_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company'),
 '0001193125-23-164839':d('transaction_condition','mention_only',None,r'Nasdaq, Inc\.',note='Listed issuer NDAQ,not Nasdaq index or ETF;approval conditions are not approvals'),
 '0001109357-23-000051':d('proposed_derivative_settlement','direct_business_subject','EXC_ComEd_derivative_settlement_202306',r'Exelon Corporation',r'In furtherance of the proposed settlement, on June 16, 2023, the SLC filed.*?\(Stipulation\), which contains the terms of the proposed settlement\.',r'The settlement is subject to court approval\..*?oppose the SLC’s motion\.',note='Private shareholder derivative settlement proposal,pending court approval and opposition;July2020 DOJ agreement is historical context,not a new DOJ settlement or actual insurance payment'),
 '0001193125-23-170235':d('tariff_in_security_name','mention_only',None,r'Atmos Energy Corporation',note='Tariff names utility securitization bonds,not newly imposed international trade tariffs;no debt/account-action input extracted'),
}


def match(pattern,text,*,unique=True):
    found=list(re.finditer(pattern,text,re.I))
    assert found and (len(found)==1 or not unique),(pattern,len(found))
    return found[0].group()


def main():
    assert not(HERE/'reviews.json').exists()
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    queue=read(HERE/'review_queue.json');assert {r['accession']for r in queue}==set(DECISIONS)
    docs={(d['issuer_id'],d['accession'],d['symbol']):d for d in read(HERE/'documents.json')};reviews=[];actual=[];scenario=[]
    clock=datetime.now(timezone.utc).isoformat()
    for q in queue:
        x=DECISIONS[q['accession']];proof=read(Path(q['directory'])/'admission.json');text=proof['visible_text'];doc=docs[('cik:'+q['cik'],q['accession'],q['symbols'][0])]
        identity=match(x['identity'],text,unique=False)
        evidence=match(x['evidence'],text) if x['evidence'] else q['hits'][0]['context']
        qualification=match(x['qualification'],text) if x['qualification'] else None
        assert all(s in text for s in [identity,evidence]+([qualification]if qualification else []))
        review=dict(event_id=doc['event_id'],accession=q['accession'],symbol=doc['symbol'],issuer_id=doc['issuer_id'],
                    version_id=doc['version_id'],content_sha256=doc['content_sha256'],source_directory=q['directory'],
                    event_role=x['role'],relation=x['relation'],episode_id=x['episode'],identity_evidence=identity,
                    relation_evidence=evidence,qualification_evidence=qualification,review_notes=x['note'],
                    actual_reviewed_at=clock,model_availability_assumption=doc['available_at'],
                    historical_semantic_processing_certified=False,polarity=None,score=None)
        reviews.append(review)
        base=dict(link_id=doc['event_id']+'__review',event_id=doc['event_id'],version_id=doc['version_id'],symbol=doc['symbol'],
                  issuer_id=doc['issuer_id'],relation=x['relation'],identity_evidence=identity,relation_evidence=evidence)
        actual.append(dict(**base,known_at=clock,review_method='Actual retrospective source review at recorded UTC time;not an automated classifier'))
        scenario.append(dict(**base,known_at=doc['available_at'],review_method='Retrospective review;counterfactual sourceacceptance+1h processing,NOT observed historical annotation'))
    save('reviews.json',reviews);save('relations_actual_review.json',actual);save('relations_counterfactual.json',scenario)
    save('annotation_summary.json',dict(reviewed_sources=10,source_ready_records=253,source_unknown_records=23,
         nonhit_source_records_unreviewed=243,relation_counts=dict(Counter(r['relation']for r in reviews)),
         role_counts=dict(Counter(r['event_role']for r in reviews)),
         unique_issuer_story_groups=len({r['episode_id']for r in reviews if r['episode_id']}),
         story_group_not_independent_alpha_count=True,no_polarity_or_scores=True,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
