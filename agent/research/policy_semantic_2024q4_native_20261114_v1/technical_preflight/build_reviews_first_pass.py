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
 '0001193125-24-230330': d('private_merger_disclosure_complaints_voluntary_supplement','direct_business_subject','IP_DSSmith_shareholder_litigation_2024',r'International Paper Company',r'On September 19, 2024 and September 20, 2024, complaints were filed.*?incomplete or misleading\.',r'International Paper believes that the claims.*?applicable laws\.',note='Private NewYorkshareholder complaints,not agencydecision or finding of wrongdoing. SourceclockOct1notSepcomplaintdate. Full26,502characterItem8read;no valuation or forecastinputs extracted'),
 '0001193125-24-229588': d('transaction_condition','mention_only',None,r'Willis Towers Watson',note='TRANZACTprivate sale/boardapproval;HSRclearance remains condition,not granted approval'),
 '0000101829-24-000033': d('DOJ_deferred_prosecution_FCA_settlement_SEC_order','direct_policy_subject','RTX_DOJ_SEC_legacy_contracts_202410',r'RTX Corporation',r'On October 15, 2024, Raytheon Company.*?since 2012\.',r'If Raytheon and the Company each fully complies.*?DPA-1.*?against Raytheon\.',note='Explicit whollyowned subsidiary and parent obligations;DPAconditional deferral,not charges already dismissed or acquittal. Separate from AugustITARconsent. No penaltycashflows inserted into stock account'),
 '0001193125-24-240418': d('private_merger_disclosure_litigation_voluntary_supplement','direct_business_subject','K_Mars_shareholder_litigation_2024',r'Kellanova',r'In connection with the Merger, two complaints.*?\(the “New York Complaints”\)\.',r'The Company believes the claims asserted.*?such claims\.',note='PrivateNY/Illinoisactions;issuerdenies claims and supplements proxy. Full45,092characterItem8read;no dividend/valuationforecasts extracted as account/model data'),
 '0001193125-24-240019': d('general_regulatory_risk_language','mention_only',None,r'Catalent, Inc\.',note='Customeropenletter referencedbutnotreadexhibit;primarybody antitrustapprovals are generic pendingmerger risks,not new clearance'),
 '0000818479-24-000076': d('voluntary_Byte_product_suspension_FDA_consultation','named_affected_product','XRAY_Byte_FDA_consultation_202410',r'Dentsply Sirona',r'On October 24, 2024, the Company issued.*?these products\.',r'The Company’s decision was made in consultation with the U\.S\. Food and Drug Administration \(the “FDA”\)\.',note='Voluntaryprecautionary productaction in consultationwithFDA;possiblefuturefines/recalls/prosecution are risks,not already imposed FDA ban or findings'),
 '0001418135-24-000088': d('transaction_condition_and_general_risk','mention_only',None,r'Keurig Dr Pepper Inc\.',note='GHOSTfinancing/HSR/reverseterminationconditions;no actual agencyapproval or penalty'),
 '0000950103-24-015970': d('minority_buyout_proposal_and_strategic_alternatives_announced','direct_business_subject','EMR_AspenTech_proposal_and_SP_alternatives_202411',r'Emerson Electric Co\.',r'On Tuesday, November 5, 2024, the Company issued.*?\(the “S&P Divestiture”\)\.',r'There can be no assurances.*?completed at all\.',note='Companyproposal/strategic review,not signed definitive deal,completed sale,minorityvote or regulatoryapproval'),
 '0001104659-24-120337': d('transaction_condition','mention_only',None,r'Amcor',note='Berrymerger and bridgefinancing;HSR/FTC/DOJreferences are conditions,not new clearance'),
 '0001104659-24-122113': d('HSR_waiting_expired_merger_completed','direct_policy_subject','COP_MRO_FTC_2024',r'Marathon Oil Corporation',r'Following Marathon’s and ConocoPhillips’ certifications.*?November 20, 2024\.',r'On November 22, 2024, ConocoPhillips completed its previously announced acquisition of Marathon\.',note='Introductorynote read;HSRexpiryNov20and mergercompletionNov22 reported by source. Sameunderlying transaction as COPfiling;no new successor/accountcashflow contract'),
 '0001104659-24-122112': d('HSR_waiting_expired_merger_completed','direct_policy_subject','COP_MRO_FTC_2024',r'ConocoPhillips',r'Following the Company’s and Marathon’s certifications.*?November 20, 2024\.',r'On November 22, 2024, ConocoPhillips.*?Marathon Oil Corporation.*?\(“Marathon”\)\.',note='PrecedingItem2.01read;separateissuerpublication clock retained,not two independent shocks or retroactively backdated approval'),
 '0001193125-24-264718': d('general_geopolitical_risk_language','mention_only',None,r'Aptiv PLC',note='Ordinarynoteredemption;war/Ukraine/MiddleEast appear as generalrisks,not newshock'),
 '0001193125-24-268921': d('court_scheme_sanction_pending','mention_only',None,r'Aptiv PLC',note='Sanction means prospectiveRoyalCourtapproval,not geopoliticalsanction or alreadygrantedorder. No redomiciliation/accountaction extracted'),
 '0001193125-24-272269': d('EC_unconditional_clearance_other_conditions_remain','direct_policy_subject','CTLT_Novo_EC_2024',r'Catalent, Inc\.',r'On December 6, 2024, Catalent, Inc\..*?acquire Catalent\.',r'The transaction is expected.*?regulatory clearances\.',note='EuropeanCommissionclearance,not alljurisdiction approval or completed acquisition;separate from earlierFTCreview'),
 '0001193125-24-272811': d('transaction_condition_and_general_risk','mention_only',None,r'Arthur J\. Gallagher & Co\.',note='Private bridgefundingandproformaexhibits;regulatoryapprovals are pendingconditions,proforma not actualresults'),
 '0000055785-24-000107': d('general_geopolitical_risk_language','mention_only',None,r'Kimberly-Clark Corporation',note='Internal segmentrealignment andhistoricalrestatement;war/sanctions in risklanguage,not new sanctionsoractualoutcome'),
 '0001104659-24-127207': d('general_geopolitical_and_enforcement_risk','mention_only',None,r'Cencora, Inc\.',note='FrozenhistoricalsymbolABCretainedwith exactCIK/Cencoraissuer identity;ordinaryfinancing andgeneric sanctions/Ukraine/Israel/enforcement risks. No ticker/account mapping changed'),
 '0001193125-24-275765': d('general_geopolitical_and_transaction_risk','mention_only',None,r'Arthur J\. Gallagher & Co\.',note='Privateequity/debtfinancing andgenericregulatory/war risks;no newagencyaction or completed AssuredPartnersacquisition'),
 '0001193125-24-278987': d('all_regulatory_closing_conditions_fulfilled_closing_expected','direct_policy_subject','CTLT_Novo_FTC_2024',r'Catalent, Inc\.',r'On December 14, 2024, Catalent, Inc\..*?pending transaction\.',r'The companies now expect to close the transaction in the coming days\.',note='Issuers report allregulatoryclosingconditionsfulfilled;no exactHSRexpirydateoractualtransactioncompletion invented. SourcefiledDec16notDec14availability'),
 '0000753308-24-000063': d('named_utility_rate_plan_notice_parent_binding_unresolved','unknown',None,r'NextEra Energy, Inc\.',r'On December 30, 2024, FPL filed a formal notification.*?since 2022\.',r'FPL expects to file its formal request.*?February 28, 2025\.',note='SpecificFPLintentnotice,not formalrateapplication or approvedrates. Jointparentfiling/risklanguage doesnot explicitly establish targetNEEownership/parentlegalbinding here;retain unknownrelation,not noevent'),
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
    assert Counter(r['relation'] for r in reviews) == dict(direct_policy_subject=5, direct_business_subject=3, named_affected_product=1, mention_only=10, unknown=1)
    save('reviews.json', reviews); save('relations_actual_review.json', actual); save('relations_counterfactual.json', scenario)
    save('annotation_summary.json', dict(reviewed_sources=20, source_ready_records=288, source_unknown_records=16,
        nonhit_source_records_unreviewed=268, relation_counts=dict(Counter(r['relation'] for r in reviews)),
        unique_issuer_story_groups=len({r['episode_id'] for r in reviews if r['episode_id']}),
        no_polarity_or_scores=True, new_FA=0, new_accounts=0, new_benches=0))
    print('ANNOTATED', read(HERE/'annotation_summary.json'), flush=True)


if __name__ == '__main__': main()
