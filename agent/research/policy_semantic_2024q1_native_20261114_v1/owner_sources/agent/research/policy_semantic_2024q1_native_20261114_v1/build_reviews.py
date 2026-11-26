"""Explicit source-only retrospective decisions; no automatic polarity."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, x): (HERE/name).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
def d(role, relation, episode, identity, evidence=None, qualification=None, note=''):
    return dict(role=role, relation=relation, episode=episode, identity=identity,
                evidence=evidence, qualification=qualification, note=note)


DECISIONS = {
 '0001193125-24-002515': d('transaction_condition', 'mention_only', None, r'APA Corporation', note='Bridge financing and merger announcement;HSR requirements are conditions,not a new agency decision'),
 '0001193125-24-007623': d('transaction_condition_and_general_risk', 'mention_only', None, r'BlackRock, Inc\.', note='Proposed acquisition and ordinary waiting-period condition;no corporate-action input extracted'),
 '0000797468-24-000005': d('FTC_second_request_received', 'direct_policy_subject', 'OXY_CrownRock_FTC_2024', r'Occidental Petroleum Corporation', r'On January 19, 2024, Occidental and the Sellers each received.*?review of the Acquisition\.', r'A Second Request extends the waiting period.*?sooner by the FTC\.', note='Additional-information request extends waiting;not rejection,approval or completed acquisition'),
 '0001410636-24-000014': d('subsidiary_rate_application_filed', 'direct_policy_subject', 'AWK_Illinois_rate_application_2024', r'American Water Works Company, Inc\.', r'On January 25, 2024, Illinois-American Water Company.*?for new water and wastewater rates\.', r'The filing must be approved by the ICC.*?early 2025\.', note='Explicit wholly owned subsidiary;company application,not approved rates or realized incremental revenue'),
 '0000092122-24-000003': d('joint_filer_target_relationship_unresolved', 'unknown', None, r'The Southern Company', r'On February 1, 2024, Georgia Power Company.*?cooling system\.', r'This combined Form 8-K is furnished separately.*?other registrant\.', note='Exact SO filer retained but operational event names Georgia Power/Southern Nuclear;separate-filer disclaimer and earnings-call mention do not establish parent binding;not a newly issued NRC license'),
 '0001193125-24-023426': d('transaction_condition', 'mention_only', None, r'Catalent, Inc\.', note='Novo merger/carve-out approval and termination conditions,not a new agency act'),
 '0000766421-24-000009': d('DOJ_second_request_received', 'direct_policy_subject', 'ALK_Hawaiian_DOJ_2024', r'Alaska Air Group, Inc\.', r'On February 7, 2024, Alaska and Hawaiian each received.*?review of the Merger\.', r'The issuance of the Second Request extends.*?by the DOJ\.'),
 '0000950103-24-002027': d('transaction_condition_and_general_risk', 'mention_only', None, r'Gilead Sciences, Inc\.', note='CymaBay tender/merger conditions and generic pipeline risks;no new product approval or successful trial inferred'),
 '0001140361-24-006881': d('transaction_condition_and_general_geopolitical_risk', 'mention_only', None, r'Diamondback Energy, Inc\.', note='HSR is a closing condition;Russia/Ukraine/Israel-Hamas/OPEC appear in generic forward risks,not a new shock or demonstrated issuer impact'),
 '0000950103-24-002129': d('HSR_second_request_compliance_certification', 'direct_policy_subject', 'CPB_Sovos_FTC_2023', r'Campbell Soup Company', r'On February 13, 2024, the Company and Sovos issued.*?Second Request\.', r'The certification of substantial compliance triggers.*?can be consummated\.', note='Companies certify compliance;reported expected waiting expiry is not observed expiry,unconditional FTC approval or completed merger'),
 '0000009389-24-000008': d('regulatory_requirements_complete_other_conditions_remain', 'direct_policy_subject', 'BALL_Aerospace_BAE_2023', r'Ball Corporation', r'As of February 13, 2024, no other regulatory requirements.*?in the Agreement\.', note='Issuer reports no remaining regulatory requirements;other customary conditions remain,not completed divestiture. Generic war risks are separate'),
 '0001104659-24-025567': d('ongoing_consent_order_remediation_and_prior_year_termination_recap', 'direct_policy_subject', 'C_consent_orders_status_2024', r'Citigroup Inc\.', r'Continued to execute on remediation of issues identified.*?work to be done\.', r'Notably, in 2023 the Federal Reserve Board.*?foreign exchange activities\.', note='Compensation discussion gives specific ongoing2020order remediation and recaps a2015order termination in2023;not a new February2024termination or clearance of2020orders;no earlier occurrence clock invented'),
 '0001193125-24-065946': d('DOJ_former_subsidiary_settlement_parent_indemnity', 'direct_policy_subject', 'VRSK_former_financial_services_DOJ_202403', r'Verisk Analytics, Inc\.', r'On March 12, 2024, the former subsidiary.*?former Financial Services segment\.', r'Under the stock purchase agreement.*?settlement amount\.', note='Exact parent indemnity establishes relationship despite prior sale;potential civil claims resolved,not criminal conviction or independent observed payment'),
 '0001193125-24-071362': d('general_regulatory_risk_language', 'mention_only', None, r'Synopsys, Inc\.', note='Conditional board nomination for pending acquisition;export restrictions/tariffs are generic future risk,not a new export rule'),
 '0001193125-24-072713': d('subsidiary_sale_agreement_in_ongoing_chapter11', 'direct_business_subject', 'SIVB_India_sale_202403', r'SVB Financial Group', r'In connection with the Chapter 11 Case, on March 18, 2024.*?SVB Global Services India LLP\.', r'The Purchase Agreement is subject.*?customary closing conditions\.', note='Existing2023bankruptcy recap;new private sale agreement with approval/hearing pending,not completed sale,new bankruptcy or restored listed-stock tradability'),
 '0001193125-24-072735': d('business_sale_process_initiation_approved_by_board', 'direct_business_subject', 'SNPS_SoftwareIntegrity_sale_202403', r'Synopsys, Inc\.', r'On March 20, 2024, Synopsys announced.*?Software Integrity business\.', note='Board authorizes starting a sale process;not signed transaction,completed sale or government approval;generic export-risk mentions separate'),
 '0001403161-24-000021': d('private_antitrust_class_settlement_court_approval_pending', 'direct_business_subject', 'V_merchant_injunctive_settlement_202403', r'Visa Inc\. \(the "Company"\)', r'The settlement agreement resolves claims.*?Antitrust Litigation \.', r'It is subject to approval by the court\.', note='Private merchant class settlement,not government antitrust order or final court approval;no payment/price effect inferred'),
 '0000766421-24-000017': d('DOJ_timing_agreement_90day_closing_restriction', 'direct_policy_subject', 'ALK_Hawaiian_DOJ_2024', r'Alaska Air Group, Inc\.', r'On March 27, 2024, Alaska and Hawaiian entered.*?investigation of the Merger\.', note='Updates same second-request episode;90days starts on both compliance certifications,whose dates are not given;no inferred expiry date or completed merger'),
}


def match(pattern, text, unique=True):
    matches = list(re.finditer(pattern, text, re.I))
    assert matches and (len(matches) == 1 or not unique), (pattern, len(matches))
    return matches[0].group()


def main():
    assert not (HERE/'reviews.json').exists()
    for p, h in read(HERE/'preparation_manifest.json')['files'].items(): assert sha(p) == h, p
    for p, h in read(HERE/'input_dependencies.json').items(): assert sha(p) == h, p
    queue = read(HERE/'review_queue.json')
    assert {q['accession'] for q in queue} == set(DECISIONS)
    docs = {(x['issuer_id'], x['accession'], x['symbol']): x for x in read(HERE/'documents.json')}
    actual, scenario, reviews = [], [], []
    clock = datetime.now(timezone.utc).isoformat()
    for q in queue:
        x = DECISIONS[q['accession']]
        text = read(Path(q['directory'])/'admission.json')['visible_text']
        doc = docs[('cik:'+q['cik'], q['accession'], q['symbols'][0])]
        identity = match(x['identity'], text, unique=False)
        evidence = match(x['evidence'], text) if x['evidence'] else q['hits'][0]['context']
        qualification = match(x['qualification'], text) if x['qualification'] else None
        reviews.append(dict(event_id=doc['event_id'], accession=q['accession'], symbol=doc['symbol'],
            issuer_id=doc['issuer_id'], version_id=doc['version_id'], content_sha256=doc['content_sha256'],
            source_directory=q['directory'], event_role=x['role'], relation=x['relation'], episode_id=x['episode'],
            identity_evidence=identity, relation_evidence=evidence, qualification_evidence=qualification,
            review_notes=x['note'], actual_reviewed_at=clock, model_availability_assumption=doc['available_at'],
            historical_semantic_processing_certified=False, polarity=None, score=None))
        base = dict(link_id=doc['event_id']+'__review', event_id=doc['event_id'], version_id=doc['version_id'],
            symbol=doc['symbol'], issuer_id=doc['issuer_id'], relation=x['relation'], identity_evidence=identity,
            relation_evidence=evidence)
        actual.append(dict(**base, known_at=clock, review_method='Actual retrospective review at recorded UTC;not automated historical classification'))
        scenario.append(dict(**base, known_at=doc['available_at'], review_method='Retrospective counterfactual acceptance+1h processing;NOT observed historical annotation'))
    assert Counter(r['relation'] for r in reviews) == dict(direct_policy_subject=8, direct_business_subject=3, mention_only=6, unknown=1)
    save('reviews.json', reviews); save('relations_actual_review.json', actual); save('relations_counterfactual.json', scenario)
    save('annotation_summary.json', dict(reviewed_sources=18, source_ready_records=334, source_unknown_records=28,
        nonhit_source_records_unreviewed=316, relation_counts=dict(Counter(r['relation'] for r in reviews)),
        unique_issuer_story_groups=len({r['episode_id'] for r in reviews if r['episode_id']}),
        no_polarity_or_scores=True, new_FA=0, new_accounts=0, new_benches=0))
    print('ANNOTATED', read(HERE/'annotation_summary.json'), flush=True)


if __name__ == '__main__': main()
