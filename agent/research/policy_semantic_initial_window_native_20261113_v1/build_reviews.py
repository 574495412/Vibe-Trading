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
 '0000107815-23-000051':d('subsidiary_rate_case_filing','direct_policy_subject','WEC_Illinois_rate_case_202301',r'WEC Energy Group, Inc\.',r'On January 6, 2023, The Peoples Gas Light and Coke Company.*?natural gas for 2024\.',r'An ICC decision is anticipated.*?January 1, 2024\.',note='Explicit parent/subsidiary link;requested rates,not approved rates or achieved revenue;forecast customer bills largely flat retained in full source'),
 '0001628280-23-001059':d('HSR_waiting_period_expiry_update','direct_policy_subject','SEE_LiquiBox_HSR_202212',r'Sealed Air Corporation',r'The waiting period with respect to the Liqui-Box Acquisition.*?December 12, 2022\.',r'The consummation of the expected Liqui-Box Acquisition is subject to customary closing conditions\.',note='Issuer update,not a new January government decision or completed acquisition;December occurrence date does not backdate source availability;missing reading fragment repaired before annotation'),
 '0001104659-23-004834':d('general_risk_language','mention_only',None,r'Norwegian Cruise Line Holdings Ltd\.'),
 '0001193125-23-012563':d('transaction_condition_and_general_risk','mention_only',None,r'Xylem Inc\.'),
 '0000753308-23-000011':d('reported_FEC_complaint_and_allegations','direct_policy_subject','NEE_FPL_campaign_finance_complaint',r'NextEra Energy,? Inc\.',r'media articles have been published.*?Federal Election Campaign Act\.',r'FPL and NEE cannot guarantee that the FEC complaint process.*?to have occurred\.',note='Issuer reports allegations and a filed complaint;not a proven violation,completed investigation or imposed sanction;parent named explicitly'),
 '0001751788-23-000006':d('macro_uncertainty_cost_reduction_plan','direct_business_subject','DOW_macro_cost_plan_202301',r'Dow Inc\.',r'Dow Inc\. \(NYSE: DOW\) today outlined.*?economic cycle\.',r'Forward-looking statements are based on current assumptions.*?statements were made\.',note='Business plan expressly responds to macro uncertainty;cost savings/charges/layoffs are estimates or plans,not achieved results;no war cause inferred from boilerplate'),
 '0000318154-23-000011':d('FTC_second_request','direct_policy_subject','AMGN_Horizon_FTC_2023',r'Amgen Inc\.',r'On January 30, 2023, the Company and Horizon each received.*?\(the Transaction\)\.',r'Completion of the Transaction remains subject.*?Horizon\.',note='Additional-information request and waiting-period extension,not denial or completed acquisition'),
 '0001104659-23-009911':d('general_risk_language','mention_only',None,r'Norwegian Cruise Line Holdings Ltd\.'),
 '0001193125-23-041987':d('general_risk_language','mention_only',None,r'Philip Morris International Inc\.'),
 '0001410578-23-000143':d('ongoing_consent_order_remediation_statement','direct_policy_subject','C_Fed_OCC_consent_orders_2020',r'Citigroup Inc\.',r'an ongoing priority for Citi management.*?remediation efforts\.',r'Consent Orders issued in 2020.*?Currency\.',note='Ongoing issuer remediation statement;2020 orders are not new 2023 government actions and no regulator completion approval inferred'),
 '0001104659-23-025675':d('general_risk_language','mention_only',None,r'Howmet Aerospace Inc\.'),
 '0000091419-23-000023':d('general_risk_language_and_conditions','mention_only',None,r'The J\. M\. Smucker Company'),
 '0000764180-23-000041':d('target_existing_authorization_and_future_conditions','mention_only',None,r'Altria Group, Inc\.',note='Existing FDA authorization belongs to proposed acquisition target;contingent future product approvals are not current new approvals for Altria'),
 '0001193125-23-063262':d('proposed_antitrust_remedy_agreement','direct_policy_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'ICE and Black Knight are executing the Divestiture Agreement.*?Merger Agreement\.',r'Consummation of the Divestiture Transaction is subject.*?Merger\.',note='Issuer agreement seeks to address FTC concerns;not FTC approval of remedy or completed divestiture'),
 '0001140361-23-010713':d('general_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company'),
 '0001193125-23-066270':d('FTC_administrative_complaint','direct_policy_subject','ICE_BlackKnight_FTC_2023',r'Intercontinental Exchange, Inc\.',r'On March 9, 2023, the U\.S\. Federal Trade Commission.*?March 7, 2023\)\.',r'ICE and Black Knight strongly disagree.*?proposed acquisition\.',note='Filed challenge and issuer opposition,not a final judgment;grouped with earlier proposed remedy,not two independent alphas'),
 '0001193125-23-068538':d('transaction_condition_and_general_risk','mention_only',None,r'Pfizer Inc\.'),
 '0001140361-23-012785':d('general_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company'),
 '0000950103-23-005685':d('transaction_condition','mention_only',None,r'Emerson Electric Co\.'),
 '0000040545-23-000137':d('general_risk_language','mention_only',None,r'General Electric Company',note='War/IRA appear as general risks;no specific new policy effect inferred and no spin-off/dividend/accounting input extracted'),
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
    save('annotation_summary.json',dict(reviewed_sources=20,source_ready_records=392,source_unknown_records=31,
         nonhit_source_records_unreviewed=372,relation_counts=dict(Counter(r['relation']for r in reviews)),
         role_counts=dict(Counter(r['event_role']for r in reviews)),
         unique_issuer_story_groups=len({r['episode_id']for r in reviews if r['episode_id']}),
         story_group_not_independent_alpha_count=True,no_polarity_or_scores=True,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
