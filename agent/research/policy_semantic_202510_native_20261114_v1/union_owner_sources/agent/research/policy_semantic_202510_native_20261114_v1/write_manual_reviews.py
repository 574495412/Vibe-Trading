"""Source-only October decisions; no scores, prices, returns or polarity."""
from pathlib import Path
import difflib
import hashlib
import json

HERE=Path(__file__).resolve().parent
def d(role,relation,episode,identity,evidence=None,qualification=None,note=''):
    return dict(role=role,relation=relation,episode=episode,identity=identity,evidence=evidence,qualification=qualification,note=note)

M={
0:d('Solstice_private_notes_escrow_spinoff_pending_macro_boilerplate','mention_only',None,r'Honeywell International Inc\.',note='Private subsidiary financing and generic tariff/trade/geopolitical risk list; no dated macro-policy decision. No dividend or account-action input added.'),
1:d('Fed_OCC_received_all_required_merger_approvals_closing_still_conditional','direct_policy_subject','HBAN_Veritex_regulatory_202510',r'Huntington Bancshares Incorporated',r'On October 3, 2025, Huntington Bancshares Incorporated.*?All required regulatory approvals to complete the Mergers have now been received\.',r'The closing of the Mergers is expected to occur on October 20, 2025, subject to the satisfaction or waiver of the remaining customary closing conditions set forth in the Merger Agreement\.', 'Fed/OCC approval and all required regulatory approvals explicit, not completed merger or a bank earnings surprise. Date of actual source is retained.'),
2:d('LGE_KU_KPSC_rate_stipulation_not_approved_parent_binding_unknown','unknown',None,r'PPL Corporation',r'On October 20, 2025, Louisville Gas and Electric Company.*?a proposed resolution of issues.*?associated accounting matters\.',r'The agreement, as well as matters raised by non-agreeing intervenors, are subject to KPSC review and action, including approval, denial or modification\.', 'Combined header read. Regulated subjects are LG&E/KU, not automatically the listed parent. Proposed rates/ROE not enacted; no parent-level direct policy relationship certified.'),
3:d('HOLX_private_merger_agreement_announced_approvals_pending','direct_business_subject','HOLX_Blackstone_TPG_agreement_202510',r'Hologic, Inc\.',r'On October 21, 2025, Hologic, Inc\..*?Hopper Merger Sub Inc\..*?\(“ Merger Sub ”\)\.',r'The completion of the Merger is subject to the fulfillment or waiver of certain customary mutual closing conditions.*?regarding the transactions contemplated by the Merger Agreement\.', 'Full preItem8 and Item8 read; execution of private agreement, not HSR/CFIUS clearance or consummation. Contingent CVR not cash guaranteed. No merger cash-flow/account model added.'),
4:d('CNP_subsidiary_VEDO_sale_agreement_pending_regulatory_review','direct_business_subject','CNP_NFG_VEDO_sale_202510',r'CenterPoint Energy, Inc\.',r'On October 20, 2025.*?a wholly owned, indirect subsidiary of CenterPoint Energy, Inc\..*?to Buyer \(the “Transaction”\)\.',r'The completion of the Transaction is subject to customary closing conditions.*?the Purchase Agreement\.', 'Primary explicitly binds wholly-owned Seller to CNP. Signed private sale; HSR/Ohio review conditions pending; seller note only at closing, proceeds not received. Full preItem8 read; no financial account-action collection.'),
5:d('HSR_expired_Canada_conditions_met_other_clearances_shareholder_pending','direct_policy_subject','CDAY_ThomaBravo_clearances_202510',r'Dayforce, Inc\.',r'The HSR Waiting Period expired on October 20, 2025\. As of October 20, 2025, the conditions of the Merger in respect of the Competition Act \(Canada\) were also met\.',r'The closing of the Merger remains subject to the receipt of the remaining required regulatory clearances and approvals and other customary closing conditions including shareholder approval\.', 'Specific two-jurisdiction conditions satisfied, not all approvals, shareholder approval or closing. Dayforce current name does not silently change original CDAY security identity or economic pool.'),
6:d('ALB_Ketjen_KPS_and_Eurecat_private_sale_agreements_pending','direct_business_subject','ALB_Ketjen_KPS_Eurecat_sales_202510',r'ALBEMARLE CORPORATION',r'On October 25, 2025, Albemarle Corporation.*?Ketjen Corporation.*?that is a wholly-owned subsidiary of Albemarle.*?\(the “Stock Purchase Agreement”\)',r'The consummation of the Transaction is subject to customary closing conditions.*?certain other governmental authorities\.', 'Entire primary fallback read. Separate Oct23Eurecat and Oct25Ketjen private agreements remain conditional; estimated cash and impairment outlook are not realized payments or government policy actuals. One declared grouping does not certify two sales are one independent economic shock.'),
7:d('SWKS_QRVO_private_merger_agreement_approvals_pending','direct_business_subject','SWKS_QRVO_merger_agreement_202510',r'Skyworks Solutions, Inc\.',r'On October 28, 2025, Skyworks and Qorvo jointly issued a press release announcing the execution of the Merger Agreement\.',r'\(i\) the completion of the proposed transaction on anticipated terms and timing, including obtaining shareholder and regulatory approvals.*?conditions to the completion of the proposed transaction;', 'Own header and first5000preItem8 chars read; complete Item8 and outside hit contexts read. Agreement, not regulatory clearance/closing. Shared joint story with Qorvo; own source and clock.'),
8:d('SWKS_QRVO_private_merger_agreement_approvals_pending','direct_business_subject','SWKS_QRVO_merger_agreement_202510',r'Qorvo, Inc\.',r'On October 28, 2025, Qorvo and Skyworks jointly issued a press release announcing the execution of the Merger Agreement\.',r'\(i\) the completion of the proposed transaction on anticipated terms and timing, including obtaining shareholder and regulatory approvals.*?conditions to the completion of the proposed transaction;', 'Own header and first5000preItem8 chars read. Item8 exact shared blocks verified against already-read SWKS text; all10nonmatching edit operations and contexts read; all outside contexts identical. No clock borrowing; not a second independent shock.'),
9:d('OMC_note_exchange_extension_generic_macro_risks','mention_only',None,r'Omnicom Group Inc\.',note='Private exchange/consent extension and expected November closing, not a new regulatory approval or completed merger. Generic central-bank/tariff/geopolitical risk list does not override earlier policy status.'),
10:d('IPG_note_tenders_exchange_extension_generic_macro_risks','mention_only',None,r'The Interpublic Group of Companies, Inc\.',note='Private note-tender tally and exchange extension, not a regulatory event. Own source/clock; does not inherit OMC substantive details or permit upgrading pending merger.'),
11:d('LGE_KU_KPSC_CPCN_mixed_order_parent_binding_unknown','unknown',None,r'PPL Corporation',r'On October 28, 2025, the Kentucky Public Service Commission.*?and other approvals regarding several new generation facilities and construction related matters\.',r'The KPSC decided not to approve.*?beyond its original retirement date in 2027\.', 'Combined header read. Actual subsidiary order contains approvals, denials without prejudice, no CaneRunBESS CPCN and rehearing/appeal rights. Not the separate rate-case stipulation approval; direct listed-parent binding remains unknown.'),
12:d('RSG_revenue_guidance_generic_macro_risk_no_explicit_causal_attribution','mention_only',None,r'Republic Services, Inc\.',note='Full6320char primary read after frozen packet hit a table-of-contents Item8 label. Actual Item8 forecasts revenue near low end, but no explicit attribution of revision to tariffs/rates/war; generic risk list not an observed macro shock or consensus surprise. Preserve extraction deviation; no attachment read.'),
}

def main():
    assert not (HERE/'manual_review_progress.json').exists()
    assert set(M)==set(range(13))
    a=json.loads((HERE/'reading_packets.json').read_text());q=json.loads((HERE/'review_queue.json').read_text())
    s,t=a[7]['review_Item8_text'],a[8]['review_Item8_text']
    operations=difflib.SequenceMatcher(a=s,b=t,autojunk=False).get_opcodes()
    differences=[dict(operation=k,source_start=l,source_end=r,target_start=u,target_end=v,source_text=s[l:r],target_text=t[u:v])for k,l,r,u,v in operations if k!='equal']
    assert len(differences)==10 and a[7]['hit_contexts_not_contained_in_review_text']==a[8]['hit_contexts_not_contained_in_review_text']
    prefixes={}
    for i in [0,2,3,4,11]:
        text=json.loads((Path(q[i]['directory'])/'admission.json').read_text())['visible_text']
        end=min(3200,a[i]['review_start'])if i==0 else a[i]['review_start']
        prefixes[str(i)]=dict(start=0,end=end,full_prefix_read=end==a[i]['review_start'])
    for i in [7,8]:prefixes[str(i)]=dict(start=0,end=5000,full_prefix_read=False)
    notes=dict(all_frozen_packets_semantically_reviewed=True,documents=13,
        Item8_and_outside_context_characters=sum(len(x['review_Item8_text'])+sum(map(len,x['hit_contexts_not_contained_in_review_text']))for x in a),
        additional_prefixes_read=prefixes,shared_text_reading=dict(source_index=7,target_index=8,
        source_Item8_sha256=hashlib.sha256(s.encode()).hexdigest(),target_Item8_sha256=hashlib.sha256(t.encode()).hexdigest(),
        verified_exact_shared_characters=sum(r-l for k,l,r,u,v in operations if k=='equal'),all_nonmatching_edits_read=differences,outside_contexts_exact=True),
        full_primary_additional_read=dict(index=12,characters=6320,reason='Frozen extraction matched TOC label; actual Item8 recovered from unchanged complete admission text'),
        display_truncation_recovered=['HOLX prefix6000-22440 plus14000-22440 overlap','ALB first4200chars'],
        attachments_read=0,prices_or_return_labels_read=False,semantic_first_seen_historical_certified=False)
    (HERE/'manual_review_progress.json').write_text(json.dumps(M,ensure_ascii=False,indent=2)+'\n')
    (HERE/'reading_coverage_notes.json').write_text(json.dumps(notes,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
