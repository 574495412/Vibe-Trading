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
 '0001193125-22-005771':d('transaction_condition','mention_only',None,r'Take-Two Interactive Software, Inc\.'),
 '0000002488-22-000009':d('regulatory_clearance_and_pending_US_wait','direct_policy_subject','AMD_Xilinx_approvals_2022',r'Advanced Micro Devices, Inc\.',r'received clearance from the National Anti-Monopoly Policy Bureau.*?People’s Republic of China',r'AMD and Xilinx currently anticipate.*?closing of the Merger\.'),
 '0001564590-22-002563':d('transaction_condition','mention_only',None,r'Equinix, Inc\.'),
 '0001437107-22-000018':d('HSR_waiting_period_completed','direct_policy_subject','Discovery_WarnerMedia_HSR_2022',r'Discovery, Inc\.',r'The HSR Act statutory waiting period has expired.*?has also expired or otherwise been terminated\.',r'the risk that the necessary regulatory approvals.*?timely manner;',note='HSR condition status only,not all-regulatory-approval or transaction completion'),
 '0000002488-22-000026':d('all_regulatory_approvals_received','direct_policy_subject','AMD_Xilinx_approvals_2022',r'Advanced Micro Devices, Inc\.',r'AMD and Xilinx have now received all regulatory approvals required to consummate the Merger\.',r'AMD and Xilinx currently anticipate.*?closing of the Merger\.'),
 '0001628280-22-002794':d('general_risk_language','mention_only',None,r'Westinghouse Air Brake Technologies Corp ?oration'),
 '0001193125-22-046602':d('transaction_extension_pending_approval','direct_business_subject','MTB_PeoplesUnited_2022',r'M&T Bank Corporation',r'Pursuant to the Amendment, the parties amended Section 8\.1\(c\).*?June 1, 2022\.',r'As of February 18, 2022, regulatory approval.*?by the parties\.',note='Actual contractual extension;Federal Reserve approval not yet received,not a new government approval'),
 '0001352010-22-000022':d('war_related_outlook_withdrawal','direct_geopolitical_subject','EPAM_regional_disclosures_202203',r'EPAM Systems, Inc\.',r'On February 28, 2022, EPAM Systems, Inc\..*?military actions in Ukraine\.',note='Explicit military-action link;no magnitude,market surprise or polarity inferred;exhibit not included'),
 '0001141391-22-000027':d('government_restriction_compliance','direct_policy_subject','Mastercard_Ukraine_response_202203',r'Mastercard',r'In response to the invasion of Ukraine.*?all required restrictions\.',r'While our global business fundamentals remain strong.*?related to Ukraine\.'),
 '0001467373-22-000127':d('geographic_exposure_disclosure','direct_business_subject','ACN_Russia_disclosures_202203',r'Accenture plc',r'In response to inquiries from investors and analysts.*?0 people in Belarus\.',note='Historical issuer exposure only;no policy action or war cause stated in the primary Item8.01'),
 '0000109198-22-000004':d('war_related_divestment_commitment','direct_geopolitical_subject','TJX_Familia_commitment_202203',r'The TJX Companies, Inc\.',r'Given the recent Russian invasion on Ukraine.*?support of the people of Ukraine\.',r'TJX does not have any sales in Russia or Ukraine\.',note='Commitment,not completed sale;investment loss/impairment remain conditional;no action-ledger input'),
 '0001467373-22-000131':d('Russia_business_discontinuation_statement','direct_business_subject','ACN_Russia_disclosures_202203',r'Accenture plc',r'On March 3, 2022, Accenture plc.*?business in Russia\.',note='Primarybody does not specify a policy/war cause;no cause inherited from other filings;exhibit not included'),
 '0001352010-22-000026':d('Russia_customer_service_discontinuation','direct_business_subject','EPAM_regional_disclosures_202203',r'EPAM Systems, Inc\.',r'On March 4, 2022, EPAM Systems, Inc\..*?Russia-based customers\.',note='Published intended customer-service exit;no additional sanctions cause or implementation completion inferred;exhibit not included'),
 '0001193125-22-068188':d('regulatory_approval_received','direct_policy_subject','MTB_PeoplesUnited_2022',r'M&T Bank Corporation',r'On March 4, 2022, M&T Bank Corporation.*?Federal Reserve System',r'The closing of the Merger is expected.*?Merger Agreement\.'),
 '0000055785-22-000015':d('director_biography_only','mention_only',None,r'Kimberly-Clark Corporation',note='FDA mention describes a nominee’s past government position,not company regulatory action'),
 '0001193125-22-066935':d('general_risk_language','mention_only',None,r'Discovery, Inc\.',note='War appears in forward-looking risks;routine securities-registration effectiveness not treated as an operating-policy shock'),
 '0001437107-22-000057':d('Russia_broadcast_suspension_statement','direct_business_subject','Discovery_Russia_service_202203',r'Discovery, Inc\.',r'On March 9, 2022, Discovery, Inc\..*?services in Russia\.',r'The Company does not believe.*?results of operations\.',note='No explicit primarybody policy/war cause;retain published limited-financial-impact qualification'),
 '0001868275-22-000023':d('issuer_sanctions_exposure_statement','direct_policy_subject','CEG_nuclear_fuel_statement_202203',r'Constellation Energy Corporation',r'In light of reports regarding proposed U\.S\. government sanctions.*?any potential sanctions\.',r'none of the Company\x27s existing nuclear fuel contracts.*?any potential sanctions\.',note='Current contracts reported unaffected;proposed/potential sanctions do not become implemented sanctions or a shortage'),
 '0001104659-22-035047':d('general_risk_language','mention_only',None,r'Boston Scientific Corporation'),
 '0000759944-22-000049':d('regulatory_approval_received','direct_policy_subject','CFG_Investors_approval_202203',r'Citizens Financial Group, Inc\.',r'On March 24, 2022, Citizens Financial Group.*?combination of cash and stock\.',r'The acquisition is anticipated.*?closing conditions\.'),
 '0000950103-22-005264':d('transaction_condition','mention_only',None,r'HP Inc\.'),
 '0000713676-22-000028':d('issuer_rate_forecast_and_outlook_revision','corporate_macro_outlook','PNC_rate_outlook_202203',r'The PNC Financial Services Group, Inc\.',r'The Corporation’s economic group recently updated.*?0\.25% in December\.',r'For the full year 2022, compared to full year 2021.*?guidance remains unchanged\.',note='PNC’s own forecast and guidance,not a FOMC actual,market consensus snapshot or economic surprise'),
}


def match(pattern,text,*,unique=True):
    found=list(re.finditer(pattern,text,re.I))
    assert found and (len(found)==1 or not unique),(pattern,len(found))
    return found[0].group()


def main():
    assert not(HERE/'reviews.json').exists()
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    queue=read(HERE/'review_queue.json');assert {r['accession']for r in queue}==set(DECISIONS)
    docs={d['accession']:d for d in read(HERE/'documents.json')};reviews=[];actual=[];scenario=[]
    clock=datetime.now(timezone.utc).isoformat()
    for q in queue:
        x=DECISIONS[q['accession']];proof=read(Path(q['directory'])/'admission.json');text=proof['visible_text'];doc=docs[q['accession']]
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
    save('annotation_summary.json',dict(reviewed_sources=22,source_ready_records=314,source_unknown_records=21,
         nonhit_source_records_unreviewed=292,relation_counts=dict(Counter(r['relation']for r in reviews)),
         role_counts=dict(Counter(r['event_role']for r in reviews)),
         unique_issuer_story_groups=len({r['episode_id']for r in reviews if r['episode_id']}),
         story_group_not_independent_alpha_count=True,no_polarity_or_scores=True,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
