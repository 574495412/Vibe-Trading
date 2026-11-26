"""Independent annual review/source/optional-term reconciliation,no returns."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib,json

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'lineage_verification.json').exists()
    freeze=read(HERE/'implementation_freeze.json');deps={**freeze['owner_hashes'],**freeze['input_hashes']}
    for p,h in deps.items():assert sha(p)==h,p
    before=HERE/'native_owner_before/issuer_repurchase_news.py'
    assert sha(before)==read(HERE/'protocol.json')['native_owner_before'][str(ROOT/'agent/backtest/loaders/issuer_repurchase_news.py')]
    assert sha(before)==sha(PARENT/'owner_sources/agent/backtest/loaders/issuer_repurchase_news.py')
    parent_seal=read(PARENT/'evidence_manifest.json')
    for p,h in parent_seal['files'].items():assert sha(p)==h,p
    docs=read(HERE/'union_documents.json');links=read(HERE/'union_relations.json');terms=read(HERE/'union_terms.json')
    assert len(docs)==len(links)==len(terms)==60 and len({r['event_id']for r in docs})==60
    original={(e['cik'],e['accession']):e for e in read(CORPUS/'manifest.json')['events']}
    queue=read(PARENT/'review_queue.json');by_event={d['event_id']:d for d in docs};by_link={r['link_id']:r for r in links}
    plans={r['i']:r for p in HERE.glob('review_plan_*.json')for r in read(p)}
    assert set(plans)==set(range(43))
    reviewed=read(HERE/'manual_reviews.json');records={r['accession']:r for r in reviewed}
    new_docs=read(HERE/'documents.json');new_event_ids={d['event_id']for d in new_docs}
    checked_fields=source_dates=effect_spans=0
    for term in terms:
        link=by_link[term['link_id']];doc=by_event[link['event_id']]
        match=next(q for q in queue if q['content_sha256']==doc['content_sha256']and q['symbols']==[doc['symbol']])
        meta=original[(match['cik'],match['accession'])];source=read(match['admission_path']);text=source['visible_text']
        assert doc['issuer_id']=='cik:'+meta['cik']and doc['published_at']==meta['published_at']and doc['available_at']==meta['modeled_available_at']
        assert doc['source_url']==source['source_url']and doc['content_sha256']==source['document_sha256']
        assert link['symbol']==doc['symbol']and link['issuer_id']==doc['issuer_id']and link['version_id']==doc['version_id']
        assert link['identity_evidence']in text and term['terms_evidence']==link['relation_evidence']and term['terms_evidence']in text
        if doc['event_id']in new_event_ids:
            r=records[meta['accession']];p=plans[r['number']]
            assert text[r['exact_review_span_start']:r['exact_review_span_end']]==r['evidence']==term['terms_evidence']
            assert term['authorization_state']==r['state']==p['state']and term['program_change']==r['program_change']==p['change']
            assert term['instrument_scope']==r['instrument_scope']==p['scope']
            assert not r['quantity_or_cap_amount_parsed']and not r['execution_completed_certified']
        for field,label in [('authorization_date','authorization_date_text'),('effective_date','effective_date_text')]:
            if term[field]is None:assert term[label]is None
            else:
                assert term[label]in term['terms_evidence']
                assert datetime.strptime(term[label],'%B %d, %Y').date().isoformat()==term[field]
                source_dates+=1
        if term['effectiveness_status']=='not_classified':assert term['effectiveness_evidence']is None
        else:
            assert term['effectiveness_evidence']in term['terms_evidence'];effect_spans+=1
        assert term['completion_status']=='not_certified'
        checked_fields+=len(term)+len(link)+len(doc)
    # Complete the declared candidate year without certifying nonhits or
    # unobserved sources as absence of repurchase news.
    year=[e for e in original.values()if'2022-01-01'<=e['filing_date']<='2022-12-31'];statuses=Counter()
    for e in year:
        directory=CORPUS/'runtime/corpus'/(e['cik']+'__'+e['accession']);r=read(directory/'result.json');assert r['event']==e;statuses[r['status']]+=1
    year_candidates=[q for q in queue if q['filing_date'].startswith('2022-')]
    assert len(year_candidates)==60
    reviewed_accessions={e['event_id'].split('__')[1]for e in docs}
    assert reviewed_accessions=={q['accession']for q in year_candidates}
    current=[r for r in terms if r['authorization_state']=='current_authorization_disclosure']
    new_current=[r for r in reviewed if r['state']=='current_authorization_disclosure']
    exceptions={r['symbol']:r for r in reviewed if r['state']=='unresolved'}
    assert set(exceptions)=={'NXPI.US','EQT.US','STZ.US'}
    assert 'December 14, 2022'in exceptions['EQT.US']['evidence']and 'previously announced'in exceptions['EQT.US']['evidence']
    assert exceptions['STZ.US']['instrument_scope']=='other_entity_or_instrument'
    assert exceptions['NXPI.US']['instrument_scope']=='ordinary_equity'
    native=read(HERE/'native_results.json');assert native['actual_historical_review_admissions']==0
    for p,h in deps.items():assert sha(p)==h,p
    save('lineage_verification.json',dict(status='verified_2022_complete_candidate_year_input_only',
        original_first_batch_sealed_files_verified=len(parent_seal['files']),retained_old_module_exact_to_original=True,
        source_year_records=len(year),source_year_statuses=dict(statuses),reviewed_candidate_year=60,
        source_ready_nonhit_documents_not_semantically_cleared=statuses['primary_source_ready_for_semantic_review']-60,
        new_reviewed_documents=43,new_states=dict(Counter(r['state']for r in reviewed)),
        union_states=dict(Counter(r['authorization_state']for r in terms)),
        union_current_scope_counts=dict(Counter(r['instrument_scope']for r in current)),
        union_current_approval_dates_unknown=sum(r['authorization_date']is None for r in current),
        exact_term_link_document_fields_checked=checked_fields,exact_date_pairs_checked=source_dates,effectiveness_spans_checked=effect_spans,
        reviewed_source_characters=sum(sum(x['end']-x['start']for x in p['intervals'])for p in read(HERE/'reading_packets.json')),
        semantic_second_labeler_certified=False,remaining_full_window_literal_candidates=226,
        complete_media_news_coverage=False,actual_historical_review_admissions=0,
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('YEAR_LINEAGE_VERIFIED',len(year),'source records60reviews',checked_fields,'fields',source_dates,'datepairs')
if __name__=='__main__':main()
