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
 '0001193125-24-082967': d('CMA_final_approval_recap_and_transactions_completed','direct_policy_subject','WHR_Arcelik_Europe_MENA_2024',r'Whirlpool Corporation',r'On March 7, 2024, the parties received final regulatory approval.*?required for closing\.',r'On April 1, 2024, the parties closed the Contribution Transaction and MENA Sale\.',note='Reports March7clearance and April1completion;April source availability not backdated;no corporate-action account input'),
 '0001193125-24-084191': d('transaction_condition_and_general_risk','mention_only',None,r'Schlumberger',note='ChampionX acquisition announcement;HSR/CFIUS are conditions,not new approval'),
 '0000885725-24-000037': d('FTC_second_request_received','direct_policy_subject','BSX_Axonics_FTC_2024',r'Boston Scientific Corporation',r'On April 3, 2024, the Company and Axonics each received.*?review of the Merger\.',r'The issuance of the Second Request extends.*?by the FTC\.',note='Waiting extension,not denial or approval;expected secondhalf close not completion'),
 '0001140361-24-018488': d('general_geopolitical_risk_language','mention_only',None,r'Diamondback Energy, Inc\.',note='Historical Endeavor financial exhibits;OPEC/Russia/Ukraine/Israel-Hamas appear in forward risks,not observed new shock'),
 '0001193125-24-092475': d('transaction_condition_and_general_product_risk','mention_only',None,r'Vertex Pharmaceuticals Incorporated',note='Alpine transaction conditions and prospective product risks;no new FDA approval or trial result'),
 '0001193125-24-097349': d('transaction_condition','mention_only',None,r'International Paper Company',note='DS Smith recommended offer;High Court sanction means prospective scheme approval,not geopolitical sanction'),
 '0000065984-24-000037': d('FERC_docket_settlement_in_principle_approval_pending','direct_policy_subject','ETR_SystemEnergy_NewOrleans_FERC_2024',r'Entergy Corporation \(“Entergy”\)',r'On April 18, 2024, System Energy, Entergy New Orleans, and additional named Entergy subsidiaries.*?Unit Power Sales Agreement\.',r'If FERC approves the filed settlement.*?City Council\.',note='Earlier Item7and caution explicitly define targetEntergy and include namedsubs;parent link supported beyond cofiling. CityCouncil/FERCsteps remain;not final binding refund payment'),
 '0001140361-24-020511': d('general_geopolitical_risk_language','mention_only',None,r'Diamondback Energy, Inc\.',note='Private note-offering legal opinion;generic war risks not a new shock'),
 '0001140361-24-020517': d('private_merger_disclosure_complaints_and_voluntary_supplement','direct_business_subject','FANG_Endeavor_shareholder_litigation_2024',r'Diamondback Energy, Inc\.',r'Following the announcement of the Merger Agreement.*?\(the “Diamondback Complaints”\)\.',r'All of the defendants named in the Matters believe.*?will be successful\.',note='Three private shareholder suits and disclosure supplement;not agency finding or admission of liability. Full37kItem8reviewed including valuation supplement;no pricing/consensus values extracted'),
 '0001104659-24-049754': d('proposed_clearance_divestiture_package_amended','direct_business_subject','KR_Albertsons_clearance_divestiture_2023',r'The Kroger Co\.',r'On April 22, 2024, The Kroger Co\..*?October 14, 2022\.',r'The transaction is subject to fulfillment.*?proposed merger\.',note='Updated private579store package,not FTCapproval or completed sale'),
 '0001140361-24-023082': d('FTC_second_request_received','direct_policy_subject','FANG_Endeavor_FTC_2024',r'Diamondback Energy, Inc\.',r'On April 29, 2024, the Company and Endeavor each received.*?Merger Agreement\.',r'Issuance of the Second Request extends.*?by the FTC\.',note='Separate FTCprocedure from private shareholder suit;earlier withdrawal/refiling retained;no completed merger'),
 '0001193125-24-129982': d('FTC_second_request_received','direct_policy_subject','CTLT_Novo_FTC_2024',r'Catalent, Inc\.',r'On May 2, 2024, Catalent and the Novo Nordisk Foundation.*?in connection with the Merger\.',r'The effect of the Second Request is to extend.*?by the FTC\.'),
 '0000766421-24-000033': d('DOJ_compliance_certification_90day_period_started','direct_policy_subject','ALK_Hawaiian_DOJ_2024',r'Alaska Air Group, Inc\.',r'On May 7, 2024, Alaska and Hawaiian certified substantial compliance.*?Second Request\.',r'The certification of substantial compliance triggers.*?August 5, 2024\.',note='Source now states certification date and period end;do not backfill March disclosure or equate future expiry with observed DOJ clearance'),
 '0001039684-24-000037': d('transaction_condition','mention_only',None,r'ONEOK, Inc\.',note='Proposed pipeline acquisition;HSRwaiting is a closing condition'),
 '0001140361-24-026367': d('SAMR_below_threshold_transaction_notification_required','direct_policy_subject','SNPS_Ansys_SAMR_2024',r'Synopsys, Inc\.',r'On May 14, 2024, Synopsys received a notice.*?notify the transaction\.',r'At this time, Synopsys is coordinating with Ansys on next steps\.',note='Source specifically describes SAMRnotification despite below-thresholdsize;not new export restrictions or regulatory approval'),
 '0001193125-24-140617': d('private_merger_disclosure_litigation_voluntary_supplement','direct_business_subject','CTLT_Novo_shareholder_litigation_2024',r'Catalent, Inc\.',r'In connection with the proposed Merger, three purported Catalent stockholders.*?\(N\.Y\. Sup\. Ct\.\), which was filed in the Supreme Court of New York\.',r'Catalent and other named defendants in the Actions deny.*?rule or regulation\.',note='Private suits and supplemental proxy,not government adjudication;separate episode from FTCreview and shareholder vote'),
 '0001140361-24-027157': d('shareholder_merger_agreement_adopted_regulatory_conditions_remain','direct_business_subject','ANSS_Synopsys_shareholder_approval_2024',r'ANSYS, Inc\.',r'The proposals were approved by the requisite vote.*?stockholders\.',r'Pursuant to the terms of the Merger Agreement.*?that is continuing\.',note='Read incorporated Item5.07 in full;private shareholder approval,not SAMR/HSRapproval or completion;no propagation to SNPS'),
 '0001104659-24-064502': d('HSR_waiting_period_expired','direct_policy_subject','EQT_Equitrans_HSR_2024',r'EQT Corporation',r'On May 22, 2024, the waiting period under the HSR Act.*?expired\.',r'EQT and Equitrans currently expect.*?Equitrans’ shareholders\.|EQT and Equitrans currently expect.*?Equitrans\x27 shareholders\.',note='One closing condition satisfied;other conditions remain. Distinct from EQTQuantum2023FTCepisode'),
 '0001193125-24-147674': d('general_trade_policy_risk_language','mention_only',None,r'Nordson Corporation',note='Atrion merger announcement;tariff/trade policy mention is generic future risk'),
 '0001193125-24-149321': d('shareholder_merger_agreement_approved','direct_business_subject','CTLT_Novo_shareholder_approval_2024',r'Catalent, Inc\.',r'The following votes were cast at the Special Meeting \(virtually or by proxy\) and the proposal was approved: For Against Abstentions 142,764,710 1,120,850 17,174',note='Read preceding Item5.07 vote results;shareholder approval not FTCclearance,settlement of private suits or completed merger'),
 '0001104659-24-067194': d('general_geopolitical_risk_language','mention_only',None,r'Howmet Aerospace Inc\.',note='Ordinary note redemption;generic trade/sanctions risks not new policy;no account action extracted'),
 '0001193125-24-152323': d('previously_planned_spinoff_no_longer_pursued','direct_business_subject','EW_CriticalCare_disposition_2024',r'Edwards Lifesciences Corporation',r'Also on June 3, 2024.*?spin-off of the Business\.',note='Issuer changes disposition plan;no spin-off accounting or regulatory approval inferred'),
 '0000050863-24-000103': d('Fab34_JV_ancillary_commitments_and_parent_guarantee','direct_business_subject','INTC_Fab34_JV_2024',r'Intel Corporation',r'In connection with the execution of the Purchase and Sale Agreement.*?wafer purchase obligations by Intel\.',r'Intel provides a parent guarantee with respect to the obligations of Intel Ireland\.',note='Private contractual commitments/parent guarantee;geopolitical/China/Taiwan/Ukraine language is future risk,not new export rule or government subsidy'),
 '0001104659-24-073994': d('joint_filer_target_parent_relationship_unresolved','unknown',None,r'Ameren Corporation',r'On June 20, 2024, the MoPSC issued a financing order.*?Rush Island Energy Center\.',r'No registrant makes any representation as to information relating to any other registrant\.',note='Order explicitly names AmerenMissouri and its specialpurpose subsidiary;cofilerAEEparent binding not established by this source alone. Rehearing/appeal remain;no new security/account cashflow input'),
 '0001104659-24-074320': d('address_hit_only_no_new_geopolitical_policy_action','mention_only',None,r'SolarEdge Technologies, Inc\.',note='LiteralIsraelhit is executive address;source also contains ordinary debt offering and preliminarycompanyguidance including expectedIRAtaxcredits,not new government policy,war impact or actual quarterly results;ordinary businessnews not exhaustively labeled'),
 '0001193125-24-167466': d('HSR_waiting_period_expired','direct_policy_subject','IP_DSSmith_HSR_2024',r'International Paper Company',r'On June 25, 2024, International Paper Company.*?Business Combination ”\)\.',note='Issuer announces HSRwaiting expiration;not alljurisdiction clearance or completed acquisition'),
 '0001104659-24-074960': d('address_hit_only_ordinary_financing','mention_only',None,r'SolarEdge Technologies, Inc\.',note='Israelhit is executive address;note pricing is privatefinancing,not new geopolitical or policy action'),
 '0000950142-24-001719': d('all_conditioned_regulatory_clearances_obtained','direct_policy_subject','WRK_Smurfit_clearances_2024',r'WestRock Company',r'WestRock Company.*?\(the “Combination”\)\.',r'WestRock continues to expect.*?July 5, 2024\.',note='Issuer reports all outstanding regulatoryclosing clearances;expectedJuly5close not observed completion'),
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
    assert Counter(r['relation'] for r in reviews) == dict(direct_policy_subject=10, direct_business_subject=7, mention_only=10, unknown=1)
    save('reviews.json', reviews); save('relations_actual_review.json', actual); save('relations_counterfactual.json', scenario)
    save('annotation_summary.json', dict(reviewed_sources=28, source_ready_records=316, source_unknown_records=13,
        nonhit_source_records_unreviewed=288, relation_counts=dict(Counter(r['relation'] for r in reviews)),
        unique_issuer_story_groups=len({r['episode_id'] for r in reviews if r['episode_id']}),
        no_polarity_or_scores=True, new_FA=0, new_accounts=0, new_benches=0))
    print('ANNOTATED', read(HERE/'annotation_summary.json'), flush=True)


if __name__ == '__main__': main()
