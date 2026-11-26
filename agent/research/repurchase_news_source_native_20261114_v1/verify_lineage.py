"""Independent inventory/annotation/source reconciliation;not a second labeler."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib,json,re
from bs4 import BeautifulSoup

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'lineage_verification.json').exists()
    frozen=read(HERE/'implementation_freeze.json')
    deps={**frozen['owner_hashes'],**frozen['input_dependencies']}
    for p,h in deps.items():assert sha(p)==h,p
    inventory=read(HERE/'inventory.json');queue=read(HERE/'review_queue.json');protocol=read(HERE/'protocol.json')
    source=read(PARENT/'manifest.json')['events'];assert len(source)==len(inventory)==6229
    source_map={(e['cik'],e['accession']):e for e in source};qmap={(e['cik'],e['accession']):e for e in queue}
    statuses=Counter();hits=0;quarter_status=Counter();quarter_count=0
    for item in inventory:
        event=source_map[(item['cik'],item['accession'])]
        directory=PARENT/'runtime/corpus'/(item['cik']+'__'+item['accession']);result=read(directory/'result.json')
        assert result['event']==event and item['symbols']==event['symbols']and item['source_status']==result['status']
        statuses[result['status']]+=1
        if'2022-01-01'<=event['filing_date']<='2022-03-31':quarter_count+=1;quarter_status[result['status']]+=1
        if result['status']!='primary_source_ready_for_semantic_review':assert not item['literal_candidate'];continue
        admission=read(directory/'admission.json');text=admission['visible_text'];expected=[]
        for m in re.finditer(protocol['pattern']['repurchase'],text,re.I):
            start=max(0,m.start()-600);end=min(len(text),m.end()+600)
            if all(re.search(protocol['pattern'][p],text[start:end],re.I)for p in ['authority','action','security']):expected.append((m.start(),m.end(),start,end,text[start:end]))
        assert bool(expected)==item['literal_candidate']
        if expected:
            actual=qmap[(item['cik'],item['accession'])]
            assert actual['content_sha256']==admission['document_sha256']
            assert expected==[(h['literal_start'],h['literal_end'],h['context_start'],h['context_end'],h['context'])for h in actual['matches']]
            hits+=len(expected)
    assert len(queue)==286 and hits==1366
    docs=read(HERE/'documents.json');links=read(HERE/'relations.json');terms=read(HERE/'terms.json');reviews=read(HERE/'manual_reviews.json')
    assert len(docs)==len(links)==len(terms)==len(reviews)==17
    by_event={d['event_id']:d for d in docs};by_link={r['link_id']:r for r in links};field_checks=0;date_checks=0
    for term,review in zip(terms,reviews):
        link=by_link[term['link_id']];doc=by_event[link['event_id']]
        assert link['symbol']==doc['symbol']==review['symbol'] and link['issuer_id']==doc['issuer_id']
        assert link['version_id']==doc['version_id']==review['source_sha256'][:16]
        assert term['terms_evidence']==link['relation_evidence']==review['evidence']
        row=next(q for q in queue if q['accession']==review['accession'])
        text=read(row['admission_path'])['visible_text']
        assert text[review['exact_review_span_start']:review['exact_review_span_end']]==review['evidence']
        assert link['identity_evidence']in text and doc['content_sha256']==row['content_sha256']
        for value,label in [('authorization_date','authorization_date_text'),('effective_date','effective_date_text')]:
            if term[value]is None:assert term[label]is None
            else:
                assert term[label]in review['evidence']
                parsed=datetime.strptime(term[label],'%B %d, %Y').date().isoformat();assert parsed==term[value]
                date_checks+=1
        assert term['completion_status']=='not_certified'and not review['quantity_or_cap_amount_parsed']
        assert term['authorization_state']==review['authorization_state']and term['program_change']==review['program_change']and term['instrument_scope']==review['instrument_scope']
        field_checks+=len(term)+len(link)+len(doc)
    current=[r for r in reviews if r['authorization_state']=='current_authorization_disclosure']
    assert len(current)==14
    source_pin=read(HERE/'source_pin.json');headers={}
    for name in source_pin['files']:
        if name.endswith('.cs'):
            text=(HERE/'references'/name).read_text(encoding='utf-8-sig')
            assert 'Licensed under the Apache License, Version 2.0'in text;headers[name]='Apache-2.0 source header'
    native=read(HERE/'native_results.json');assert native['actual_historical_review_admissions']==0
    for p,h in deps.items():assert sha(p)==h,p
    save('reading_scope_note.json',dict(initial_full_inventory_frozen_before_content_inspection=True,
        first10candidate_contexts_previewed_before_quarter_subscope_freeze=True,
        quarter_selection='Complete first calendar quarter of the already frozen inventory,not issuers/dates selected on returns',
        reviewed_context_union_characters=sum(sum(x['end']-x['start']for x in p['intervals'])for p in read(HERE/'reading_packets.json')),
        additional_complete_Item8_characters=sum(sum(x['end']-x['start']for x in p['additional_text'])for p in read(HERE/'complete_item8_reading.json')),
        identity_cover_text_also_checked=True,full_primary_filings_or_external_exhibits_not_claimed_fully_read=True,
        actual_manual_reviews=17,independent_second_semantic_labeler=False,no_price_or_return_labels_read=True))
    save('lineage_verification.json',dict(status='verified_source_inventory_and_review_lineage',inventory_rows=6229,
        ready_rows=statuses['primary_source_ready_for_semantic_review'],unknown_rows=statuses['unknown'],literal_candidate_documents=286,literal_contexts=hits,
        Q1_source_rows=quarter_count,Q1_statuses=dict(quarter_status),Q1_literal_candidates_reviewed=17,
        Q1_nonhit_ready_documents_not_semantically_cleared=quarter_status['primary_source_ready_for_semantic_review']-17,
        reviewed_term_link_document_fields_checked=field_checks,explicit_source_date_pairs_checked=date_checks,
        current_authorization_disclosures=14,existing_program_updates=3,
        current_scope_counts=dict(Counter(r['instrument_scope']for r in current)),
        current_approval_dates_unknown=sum(r['authorization_date']is None for r in current),
        repository_metadata_license=source_pin['license'],per_file_license_headers=headers,
        semantic_label_independence_certified=False,complete_news_coverage=False,
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('LINEAGE_VERIFIED6229source_rows17reviews',field_checks,'fields',date_checks,'datepairs')
if __name__=='__main__':main()
