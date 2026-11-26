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
 '0001193125-24-172680': d('transaction_condition','mention_only',None,r'BlackRock, Inc\.',note='Preqin proposed acquisition;HSR and other approvals remain conditions,not new clearance'),
 '0001193125-24-177677': d('EPA_DOJ_consent_decree_public_comment_court_entry_pending','direct_policy_subject','MRO_FortBerthold_EPA_DOJ_2024',r'Marathon Oil Corporation',r'On July 10, 2024, we entered into a consent decree.*?resolve this matter\.',r'The consent decree is subject to a 30-day public comment period.*?by the court\.',note='Publiccomment and courtentry pending;no admission of liability. Penalty accrual and remedial requirements do not establish realized stock loss or actual payment'),
 '0001193125-24-178044': d('FTC_second_request_received','direct_policy_subject','COP_MRO_FTC_2024',r'Marathon Oil Corporation',r'On July 11, 2024, Marathon Oil and ConocoPhillips each received.*?review of the Merger\.',r'Issuance of the Second Request extends.*?by the FTC\.',note='Same FTCrequest as COPdisclosure;separate issuer relationship,not second independent policy shock;distinct from MROEPAdecree'),
 '0001104659-24-079373': d('FTC_second_request_received','direct_policy_subject','COP_MRO_FTC_2024',r'ConocoPhillips',r'On July 11, 2024, ConocoPhillips and Marathon each received.*?review of the Merger\.',r'The effect of a Second Request is to extend.*?by the FTC\.',note='Same underlying request as MROfiling;no automatic impact propagation or completed merger'),
 '0001178913-24-002195': d('address_hit_only_ordinary_workforce_disclosure','mention_only',None,r'SolarEdge Technologies, Inc\.',note='Israelhit is office address. Employeeletter concerns workforce changes;no exhibit details or new geopolitical cause inferred'),
 '0001193125-24-180432': d('transaction_condition_and_general_risk','mention_only',None,r'Darden Restaurants, Inc\.',note='Chuy transaction announcement;HSRwait and generic approval risks are conditions'),
 '0000797468-24-000125': d('HSR_waiting_period_expired_other_at_closing_conditions_remain','direct_policy_subject','OXY_CrownRock_FTC_2024',r'Occidental Petroleum Corporation',r'The Acquisition is conditioned on, among other things.*?which has occurred\.',r'With the expiration of the waiting period.*?satisfied at closing\.',note='CrownRockwaiting expired;Augustclosing anticipated. Proposed separateEcopetroltransaction retains HSR/CFIUSconditions and no definitiveagreement certainty;not its approval'),
 '0000832101-24-000035': d('transaction_condition_and_general_trade_risk','mention_only',None,r'IDEX Corporation',note='Mott acquisition pending;tariffs/trade are generic risks. Whole-document fallback covers heading punctuation'),
 '0001099800-24-000069': d('option_exercised_to_acquire_FDA_authorized_product_owner','direct_business_subject','EW_Endotronix_option_exercise_202407',r'Edwards Lifesciences Corporation',r'the Company also announced that it has exercised its option to acquire Endotronix, Inc\..*?therapeutic intervention\.',r'Each of the JenaValve and Endotronix acquisitions is subject.*?closing conditions\.',note='Read complete precedingItem7.01;FDAapproval belongs to proposedacquisitiontarget product,recent date unspecified,not new EWauthorization or completed acquisition'),
 '0001104659-24-087072': d('general_geopolitical_risk_language','mention_only',None,r'Howmet Aerospace Inc\.',note='Ordinary noteoffering/redemption;general sanctions risk not a new policy action'),
 '0001104659-24-087315': d('general_tariff_and_geopolitical_risk','mention_only',None,r'BorgWarner Inc\.',note='Ordinary note exhibits;hypothetical tariffs/wars not actual new impact'),
 '0000797468-24-000142': d('CrownRock_acquisition_completion_recap','direct_business_subject','OXY_CrownRock_FTC_2024',r'Occidental Petroleum Corporation',r'As previously disclosed, on August 1, 2024, Occidental Petroleum Corporation.*?\(“CrownRock”\)',note='Read complete introductorynote;reports Aug1completion but sourceclockAug12retained. No new account corporationaction input or completion date backfill'),
 '0001193125-24-200233': d('transaction_condition_and_general_risk','mention_only',None,r'Kellanova',note='Mars proposed merger/voting commitments;conditions not actual regulatory approvals. FullItem8 recovered after display truncation'),
 '0001104659-24-090141': d('transaction_condition_and_general_risk','mention_only',None,r'The Kroger Co\.',note='Private debt exchange conditional on merger;generic required approvals/pendinglitigation not a new agency act or amended divestiture'),
 '0001193125-24-202517': d('private_merger_disclosure_litigation_voluntary_supplement','direct_business_subject','MRO_COP_shareholder_litigation_2024',r'Marathon Oil Corporation',r'As of the date hereof, Marathon has, to its knowledge.*?with respect to the Merger\.',r'Although the outcome of, or estimate.*?are without merit\.',note='Private shareholdercomplaints and supplement;issuer denies wrongdoing. SECregistration effectiveness recap not agencymerger approval;separate from EPAdecree and FTCrequest'),
 '0000766421-24-000051': d('extended_DOJ_review_period_expired_DOT_approval_pending','direct_policy_subject','ALK_Hawaiian_DOJ_2024',r'Alaska Air Group, Inc\.',r'The Review Period expired at 12:01 a\.m\. Eastern Time on August 20, 2024\.',r'The closing of the Merger remains subject.*?previously jointly submitted\.',note='Reports extensions beyond formerlyexpectedAug5and expiryAug20;DOTapprovalstillpending. Newknowledge unavailablebefore sourceclock;not completed merger'),
 '0001104659-24-091994': d('general_geopolitical_risk_language','mention_only',None,r'Howmet Aerospace Inc\.',note='Ordinary debt issuance/swap/redemption;no new sanctions or war impact inferred'),
 '0000101829-24-000031': d('State_Department_ITAR_consent_agreement','direct_policy_subject','RTX_ITAR_State_consent_202408',r'RTX Corporation',r'On August 29, 2024, RTX Corporation.*?\(“ITAR”\)\.',r'The CA has a three-year term.*?DTCC-approved remedial compliance measures\);',note='Civilsettlement with conditional suspension and ongoingcompliance obligations;not exportban,criminalconviction or full200mcashpaid. No account penaltycashflows extracted'),
 '0001193125-24-212113': d('general_export_control_and_geopolitical_risk','mention_only',None,r'KLA Corporation',note='No dividenddata extracted;generic evolvingBISrules/war risks not a new export restriction'),
 '0001104659-24-097567': d('HSR_and_specified_clearances_obtained_other_jurisdictions_pending','direct_policy_subject','WM_Stericycle_regulatory_2024',r'Waste Management, Inc\.',r'In satisfaction of one of the closing conditions.*?September 5, 2024\.',r'The Company continues to expect.*?foreign investment laws of Spain\.',note='Specified US/Portugal/UKconditions satisfied;Canada/Spainconditions remain,not worldwide approval or completed merger'),
 '0001174922-24-000119': d('DOJ_nonprosecution_agreement_with_subsidiary','direct_policy_subject','WYNN_LasVegas_DOJ_NPA_202409',r'Wynn Resorts, Limited',r'On September 6, 2024, Wynn Las Vegas, LLC.*?18 U\.S\.C\. § 1960\.',r'The DOJ agreed that, subject.*?certain reserved claims\.',note='Explicit whollyowned indirectsubsidiary;conditional nonprosecution and reservedrights,not unconditional immunity or allfuture investigations ended'),
 '0001193125-24-215563': d('general_geopolitical_and_trade_risk','mention_only',None,r'Aptiv PLC',note='Ordinary conditional debtredemption;general Ukraine/MiddleEast/tradelaw risks do not identify newshock'),
 '0001140361-24-040610': d('general_geopolitical_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company',note='Juniper financial exhibits;generic Russia/Ukraine/MiddleEast risks not actual new event'),
 '0001140361-24-040726': d('HSR_waiting_period_expired','direct_policy_subject','FANG_Endeavor_FTC_2024',r'Diamondback Energy, Inc\.',r'Following the Company\x27s and Endeavor\x27s certifications.*?September 9, 2024\.',note='FTCwaiting expiry. SeparateDelawareprivateaction/fee described;not a disposition of the Aprilfederaldisclosurecomplaints or all litigation. No successor/action account contract changed'),
 '0000072971-24-000206': d('named_bank_policy_relationship_parent_binding_unresolved','unknown',None,r'Wells Fargo & Company',r'On September 12, 2024, Wells Fargo & Company issued.*?risk management practices\.',note='Parentdisclosure explicitly reports bankOCCagreement,not geopoliticalsanctions action;sourcealone doesnot explicitly establish bankownership/parent legalbinding. Retain exactannouncement and unknown targetrelation,not no event'),
 '0001140361-24-040886': d('general_geopolitical_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company',note='Creditfacilities and commitmenttermination;genericconflict risks not actual newpolicy'),
 '0001140361-24-041069': d('general_geopolitical_risk_language','mention_only',None,r'Hewlett Packard Enterprise Company',note='Preferredoffering;generic war/conflict risks not actual newshock;no distributions/accountinput extracted'),
 '0001413329-24-000160': d('transaction_condition','mention_only',None,r'Philip Morris International Inc\.',note='Vecturaproposed sale subject to regulatoryapproval;estimatedloss is preliminarycompanyestimate,not completed sale or policyshock'),
 '0001104659-24-102483': d('Canada_supplementary_information_request_other_clearances_partial','direct_policy_subject','WM_Stericycle_regulatory_2024',r'Waste Management, Inc\.',r'On September 23, 2024, each of the Company and Stericycle received.*?proposed Merger\.',r'The Merger remains subject to clearance.*?fourth quarter of 2024\.',note='NewCanadaSIRextends waiting;Spanishantitrustnowcleared but Spainforeigninvestmentstillpending;not allregulatoryconditions met'),
 '0001193125-24-228665': d('FTC_consent_agreement_arbitration_condition_remains','direct_policy_subject','CVX_HES_FTC_second_request_20231207',r'Hess Corporation',r'On September 30, 2024, the FTC announced.*?Consent Agreement ”\)',r'The completion of the Merger remains subject.*?arbitration\.',note='Same consent asCVXfiling;JohnHessboardrestriction and ongoingarbitration retained. July1HSRexpiryrecap not backdated;not completed merger'),
 '0000950142-24-002464': d('FTC_consent_agreement_arbitration_condition_remains','direct_policy_subject','CVX_HES_FTC_second_request_20231207',r'Chevron Corporation',r'On September 30, 2024, the FTC announced.*?Consent Agreement ”\)',r'The completion of the Merger remains subject.*?arbitration\.',note='Same consent asHESfiling;sharedlegacyepisodeID retained,not two independent shocks. Boardrestriction/arbitration/HSRmaintenanceconditions remain'),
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
    assert Counter(r['relation'] for r in reviews) == dict(direct_policy_subject=12, direct_business_subject=3, mention_only=15, unknown=1)
    save('reviews.json', reviews); save('relations_actual_review.json', actual); save('relations_counterfactual.json', scenario)
    save('annotation_summary.json', dict(reviewed_sources=31, source_ready_records=329, source_unknown_records=25,
        nonhit_source_records_unreviewed=298, relation_counts=dict(Counter(r['relation'] for r in reviews)),
        unique_issuer_story_groups=len({r['episode_id'] for r in reviews if r['episode_id']}),
        no_polarity_or_scores=True, new_FA=0, new_accounts=0, new_benches=0))
    print('ANNOTATED', read(HERE/'annotation_summary.json'), flush=True)


if __name__ == '__main__': main()
