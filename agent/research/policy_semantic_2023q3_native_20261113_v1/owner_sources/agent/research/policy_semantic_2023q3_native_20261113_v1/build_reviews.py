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
 '0001193125-23-187760':d('additional_antitrust_divestiture_agreement','direct_policy_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'ICE and Black Knight are executing the OB Divestiture Agreement.*?remain ongoing\.',r'Consummation of the OB Divestiture Transaction is subject.*?\(a “ Restraint ”\);',note='Agreement seeks to address alleged FTC concerns;not approved remedy or completed divestiture'),
 '0001193125-23-189180':d('private_patent_retrial_verdict','direct_business_subject','AVY_Adasa_patent_retrial_2023',r'Avery Dennison Corporation',r'On July 18, 2023, the jury in the retrial issued a verdict.*?by the jury\.',r'The Company has strong grounds to appeal.*?jury verdict\.',note='Private patent jury verdict;appeal planned. Sanctions refers to past court procedure,not geopolitical sanctions;liability estimate not realized loss'),
 '0000202058-23-000045':d('HSR_waiting_period_expiry_update','direct_policy_subject','LHX_Aerojet_HSR_2023',r'L3Harris Technologies, Inc\.',r'The waiting period under the HSR Act has expired\.',r'L3Harris expects the Merger.*?remaining closing conditions\.'),
 '0000915913-23-000160':d('transaction_condition','mention_only',None,r'Albemarle Corporation'),
 '0001193125-23-196808':d('transaction_condition_and_general_risk','mention_only',None,r'Biogen Inc\.'),
 '0001104659-23-085841':d('general_risk_language','mention_only',None,r'Howmet Aerospace Inc\.'),
 '0001032208-23-000040':d('general_risk_language','mention_only',None,r'Sempra',note='No stock-split input extracted;general regulatory/trade risks do not establish a new policy action'),
 '0001193125-23-204472':d('FTC_timing_agreement_with_closing_restriction','direct_policy_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'On August 7, 2023, Intercontinental Exchange, Inc\..*?\(the “ Timing Agreement ”\) with the Federal Trade Commission \(the “ FTC ”\)',r'Black Knight and ICE agreed to refrain.*?submission to the FTC\.',note='Joint stipulation and timing agreement;not unrestricted closure or final approval of every remedy'),
 '0001213900-23-064568':d('general_transaction_risk_language','mention_only',None,r'ONEOK, Inc\.'),
 '0001628280-23-029483':d('Russia_business_sale_announced','direct_business_subject','FLT_Russia_business_exit_202308',r'FLEETCOR Technologies, Inc\.',r'On August 15, 2023, FLEETCOR Technologies, Inc\..*?local investment group\.',r'The transaction divests all of FLEETCOR\x27s operations in Russia\.',note='No war/sanctions cause inferred;share-repurchase terms not extracted as account inputs'),
 '0001104659-23-092567':d('FTC_agreement_containing_consent_order','direct_policy_subject','EQT_Quantum_FTC_2023',r'EQT Corporation',r'On August 16, 2023, the U\.S\. Federal Trade Commission.*?effective as of such date\.',r'As a result of the ACCO.*?next seven business days\.',note='Review resolved subject to specified ongoing conditions;expected acquisition completion is not actual completion'),
 '0000009389-23-000031':d('transaction_condition_and_general_risk','mention_only',None,r'Ball Corporation'),
 '0000092122-23-000075':d('joint_filer_target_relationship_unresolved','unknown',None,r'The Southern Company',r'On August 30, 2023, as provided.*?\(the “Application”\)\.',r'The ultimate outcome of these matters cannot be determined at this time\.',note='Georgia Power is the explicit applicant;cofiling and general caution alone do not establish target-parent binding. Proposed stipulation is not final approval'),
 '0000072903-23-000131':d('PSCW_staff_recommendation','direct_policy_subject','XEL_NSPWisconsin_rate_case_2023',r'Xcel Energy Inc\.',r'On Sept\. 1, 2023, the PSCW Staff.*?52\.5%\.',r'A PSCW decision is anticipated.*?January 2024\.',note='Primarybody explicitly identifies wholly owned subsidiary;staff recommendations are not final commission rates;earlier April filing does not backdate availability'),
 '0001193125-23-227040':d('FTC_consent_agreement_further_approvals_pending','direct_policy_subject','AMGN_Horizon_FTC_2023',r'Amgen Inc\.',r'On September 1, 2023, Amgen and Horizon announced.*?Acquisition\.',r'As a result of the consent order agreement.*?close the Acquisition\.',note='Expected stipulated court orders and Irish approvals remain pending in this disclosure'),
 '0001193125-23-228161':d('court_dismissal_TRO_dissolution_Irish_hearing_pending','direct_policy_subject','AMGN_Horizon_FTC_2023',r'Amgen Inc\.',r'Later on September 1, 2023, the U\.S\. District Court.*?restraining order\.',r'On September 5, 2023, the Irish High Court.*?Irish law\.',note='Source states FTC lawsuit ended;not completed acquisition or all-jurisdiction approval'),
 '0001193125-23-228147':d('merger_completed_divestitures_pending','direct_business_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'on September 5, 2023, Sub merged.*?\(the “ Merger ”\)\.',r'The divestitures are expected to be completed within the next 20 days\.',note='Incorporated introductory note read;completed merger,remaining divestitures not yet completed;no corporate-action account contract changed'),
 '0001193125-23-229585':d('general_risk_language','mention_only',None,r'KLA Corporation'),
 '0001104659-23-099123':d('proposed_clearance_related_divestiture','direct_business_subject','KR_Albertsons_clearance_divestiture_2023',r'Kroger',r'On September 8, 2023, Kroger and Albertsons.*?October 14, 2022\.',r'The transaction is subject to fulfillment.*?proposed merger\.',note='Signed private divestiture plan tied to seeking clearance;not FTC approval or completed divestiture'),
 '0001193125-23-232051':d('general_risk_language','mention_only',None,r'The J\. M\. Smucker Company'),
 '0001193125-23-233011':d('transaction_end_date_extension_Irish_hearing_pending','direct_business_subject','AMGN_Horizon_FTC_2023',r'Amgen Inc\.',r'On September 11, 2023, Amgen and Horizon jointly acknowledged.*?December 12, 2023\)\.',r'As also previously disclosed.*?Irish law\.',note='Contractual end-date extension,not reinstated FTC restrictions or completed acquisition'),
 '0001193125-23-235792':d('required_divestitures_completed','direct_business_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'On September 15, 2023, Intercontinental Exchange, Inc\..*?Constellation Software, Inc\.',r'The terms of ICE’s agreement with the FTC required.*?September 5, 2023\.',note='Reported completion of the specified divestitures;not a claim all future legal obligations have ended'),
 '0001193125-23-236562':d('Russia_investment_sale_completed','direct_business_subject','IP_Ilim_Russia_exit_202309',r'International Paper Company',r'On September 18, 2023, International Paper Company.*?\(the “ Transaction ”\)\.',note='No sanctions/war cause inferred from geography;no account-action cash flow extracted'),
 '0000950142-23-002436':d('transaction_condition_and_general_risk','mention_only',None,r'WestRock Company'),
 '0001193125-23-239165':d('transaction_condition','mention_only',None,r'Cisco Systems, Inc\.'),
 '0001193125-23-242617':d('general_risk_language','mention_only',None,r'Biogen Inc\.',note='Acquisition completion is reported but primarybody does not identify a new product authorization;generic regulatory/clinical risks do not establish a new FDA decision'),
 '0001104659-23-103737':d('parent_emissions_goal_reaffirmation_linked_to_IRP','direct_business_subject','AEE_parent_emissions_goal_202309',r'Ameren Corporation',r'In connection with the 2023 IRP filing.*?2045\.',r'Achieving these goals will be dependent.*?economic policies\.',note='Explicit parent goal statement only;not automatic attribution of Union Electric’s non-binding IRP or NRC license expectations as parent government approvals'),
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
    save('annotation_summary.json',dict(reviewed_sources=27,source_ready_records=243,source_unknown_records=26,
         nonhit_source_records_unreviewed=216,relation_counts=dict(Counter(r['relation']for r in reviews)),
         role_counts=dict(Counter(r['event_role']for r in reviews)),
         unique_issuer_story_groups=len({r['episode_id']for r in reviews if r['episode_id']}),
         story_group_not_independent_alpha_count=True,no_polarity_or_scores=True,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
