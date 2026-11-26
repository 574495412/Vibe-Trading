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
 '0001193125-22-095234':d('transaction_condition','mention_only',None,r'S&P Global Inc\.'),
 '0000831259-22-000017':d('general_risk_language','mention_only',None,r'Freeport-McMoRan Inc\.',note='Export-license extension and war appear as risks;not a newly reported license change or dated operating impact'),
 '0001628280-22-008317':d('specific_war_operating_impact_disclosure','direct_geopolitical_subject','SEE_Ukraine_operating_risk_202204',r'Sealed Air Corporation',r'The conflict between Russia and Ukraine has had.*?outside the region\.',r'While our exposure to the region is small.*?unpredictable\.',note='Issuer expressly states operating/employee impact;future severity and sanctions effects uncertain,no shock magnitude or polarity assigned'),
 '0000831259-22-000021':d('general_risk_language','mention_only',None,r'Freeport-McMoRan Inc\.',note='Debt-offering completion does not make forward-looking export-license/war risks a new policy action'),
 '0001104659-22-046544':d('regulatory_information_request_and_subpoena','direct_policy_subject','ATVI_thirdparty_trading_inquiry_202204',r'Activision Blizzard, Inc\.',r'Activision Blizzard received a voluntary request for information from the SEC and a grand jury subpoena from the DOJ.*?proposed transaction\.',r'Activision Blizzard has informed these authorities.*?investigations\.',note='Source says investigations concern third-party trading,not proven company misconduct;reported senators’ FTC letter is not an FTC decision;no earlier request date inferred'),
 '0001193125-22-113240':d('contract_sanctions_provision','mention_only',None,r'PG&E Corporation',note='Financing-agreement sanctions provisions,not newly implemented sanctions or reported issuer violation'),
 '0001193125-22-145661':d('transaction_condition_and_general_risk','mention_only',None,r'Pfizer Inc\.',note='Current approved target product is not a newly announced approval for Pfizer;future acquisition conditions are retained,no assumed completion'),
 '0001413329-22-000047':d('general_risk_language','mention_only',None,r'Philip Morris International Inc\.'),
 '0001193125-22-151938':d('general_risk_language','mention_only',None,r'Diamondback Energy, Inc\.'),
 '0000950142-22-001706':d('general_risk_language','mention_only',None,r'Carnival Corporation',note='Broad forward-looking travel-demand risk,not a separately dated or isolated war-driven demand change'),
 '0001193125-22-161016':d('transaction_condition','mention_only',None,r'Broadcom Inc\.'),
 '0001193125-22-175500':d('general_risk_language','mention_only',None,r'KLA Corporation',note='No dividend/repurchase input extracted;war appears in general forward-looking conditions'),
 '0001410636-22-000126':d('subsidiary_rate_case_order_with_parent_binding','direct_policy_subject','AWK_Hawaii_rate_order_202206',r'American Water Works Company, Inc\.',r'On June 16, 2022, the Public Utilities Commission.*?American Water Works Company, Inc\.',r'New rates will be effective upon subsequent approval by the HPUC of final tariffs\.',note='Primarybody explicitly binds subsidiary to parent;settlement order is approved but final-tariff effectiveness remains conditional'),
 '0001193125-22-178761':d('transaction_condition','mention_only',None,r'Allegion plc'),
 '0000065984-22-000100':d('regulatory_settlement_filing_and_parent_financial_link','direct_policy_subject','ETR_SystemEnergy_partial_settlement_202206',r'Entergy Corporation',r'A \$588 million total System Energy settlement would.*?credit metrics\.',r'The Settlement is expressly contingent upon the approval of the FERC and the Mississippi Commission\. It has been approved by the Mississippi Commission\.',note='Explicit parent impact statement;FERC approval remains pending,other regulators may join;not a completed universal settlement or actual refund receipt'),
 '0000107815-22-000240':d('general_risk_language_in_joint_filing','mention_only',None,r'WEC Energy Group, Inc\.',note='Subsidiary plant-retirement plans are disclosed,war appears only in general risks;no war cause or policy impact inferred from joint filing'),
 '0001001082-22-000024':d('DOJ_term_sheet_approval','direct_policy_subject','DISH_TMobile_term_sheet_202206',r'DISH Network Corporation',r'On June 21, 2022, the U\.S\. Department of Justice approved.*?June 15, 2022\.',r'As a result of this approval.*?June 21, 2022\.',note='Source became available on its filing/processing clock,not backdated to the earlier approval date'),
 '0000092122-22-000033':d('joint_filer_target_relationship_unresolved','unknown',None,r'The Southern Company',r'On June 24, 2022, Georgia Power Company.*?Georgia Public Service Commission.*?2022\.',r'Georgia Power expects.*?at this time\.',note='Primarybody names Georgia Power as rate-case applicant;cofiling identity alone does not establish target parent relationship;pending proposed rates are not approved tariffs'),
 '0001104659-22-074542':d('transaction_condition','mention_only',None,r'Celanese Corporation'),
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
    save('annotation_summary.json',dict(reviewed_sources=19,source_ready_records=310,source_unknown_records=31,
         nonhit_source_records_unreviewed=291,relation_counts=dict(Counter(r['relation']for r in reviews)),
         role_counts=dict(Counter(r['event_role']for r in reviews)),
         unique_issuer_story_groups=len({r['episode_id']for r in reviews if r['episode_id']}),
         story_group_not_independent_alpha_count=True,no_polarity_or_scores=True,new_FA=0,new_accounts=0,new_benches=0))
    print('ANNOTATED',read(HERE/'annotation_summary.json'),flush=True)


if __name__=='__main__':main()
