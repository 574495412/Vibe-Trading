"""Independent exact-source and completed-year ledger audit,no returns."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib,json
HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'repurchase_news_2025_native_20261114_v1'
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'lineage_verification.json').exists()
 f=read(HERE/'implementation_freeze.json');deps={**f['owner_hashes'],**f['input_hashes'],str(HERE/'verify_lineage.py'):sha(HERE/'verify_lineage.py')}
 for p,h in deps.items():assert sha(p)==h,p
 assert sha(CORPUS/'terminal_evidence_manifest.json')=='32565ec4993b24f9776d7bce7a9326da21236f435ca49d446e136ecbf69d90bc'
 assert sha(PREVIOUS/'evidence_manifest.json')=='01f9540232876398086da732a042f563b241f240449aa9437e167077c65c0453'
 for p,h in read(PREVIOUS/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
 docs=read(HERE/'union_documents.json');links=read(HERE/'union_relations.json');terms=read(HERE/'union_terms.json');assert len(docs)==len(links)==len(terms)==286 and len({d['event_id']for d in docs})==286
 completion=read(PREVIOUS/'completion.json')
 for rows,key in [(docs,'final_union_documents'),(links,'final_union_relations'),(terms,'final_union_terms')]:assert rows[:237]==read(PREVIOUS/completion[key])
 queue=read(PARENT/'review_queue.json');original={(e['cik'],e['accession']):e for e in read(CORPUS/'manifest.json')['events']};by_event={d['event_id']:d for d in docs};by_link={r['link_id']:r for r in links};reviewed=read(HERE/'manual_reviews.json');records={r['accession']:r for r in reviewed};new_ids={d['event_id']for d in docs[237:]};plans={r['i']:r for p in HERE.glob('review_plan_*.json')for r in read(p)};assert set(plans)==set(range(49));packets=read(HERE/'reading_packets.json');fields=datepairs=qualifiers=0
 for term in terms:
  link=by_link[term['link_id']];doc=by_event[link['event_id']];q=next(q for q in queue if q['content_sha256']==doc['content_sha256']and q['symbols']==[doc['symbol']]);meta=original[(q['cik'],q['accession'])];source=read(q['admission_path']);text=source['visible_text']
  assert doc['issuer_id']=='cik:'+meta['cik']and doc['published_at']==meta['published_at']and doc['available_at']==meta['modeled_available_at']
  assert doc['source_url']==source['source_url']and doc['content_sha256']==source['document_sha256']and link['identity_evidence']in text
  assert link['symbol']==doc['symbol']and link['issuer_id']==doc['issuer_id']and link['version_id']==doc['version_id']
  assert term['terms_evidence']in link['relation_evidence']and link['relation_evidence']in text
  if doc['event_id']in new_ids:
   r=records[meta['accession']];p=plans[r['number']];assert text[r['exact_review_span_start']:r['exact_review_span_end']]==r['evidence']==term['terms_evidence']
   assert text[r['relation_span_start']:r['relation_span_end']]==r['relation_evidence']==link['relation_evidence']
   assert term['authorization_state']==r['state']==p['state']and term['program_change']==r['program_change']==p['change']and term['instrument_scope']==r['instrument_scope']==p['scope']
   assert r['source_multiple_filers']==source['source_has_multiple_filers']
   assert term['terms_known_at']==link['known_at']==r['reviewed_at']
   assert not r['quantity_or_cap_amount_parsed']and not r['execution_completed_certified']and not r['security_class_purchase_certified']
   intervals=packets[r['number']]['intervals'];assert all(any(x['start']<=a and b<=x['end']for x in intervals)for a,b in [(r['exact_review_span_start'],r['exact_review_span_end']),(r['relation_span_start'],r['relation_span_end'])])
  for field,label in [('authorization_date','authorization_date_text'),('effective_date','effective_date_text')]:
   if term[field]is None:assert term[label]is None
   else:assert term[label]in term['terms_evidence']and datetime.strptime(term[label],'%B %d, %Y').date().isoformat()==term[field];datepairs+=1
  if term['effectiveness_status']=='not_classified':assert term['effectiveness_evidence']is None
  else:assert term['effectiveness_evidence']in term['terms_evidence'];qualifiers+=1
  assert term['completion_status']=='not_certified';fields+=len(term)+len(link)+len(doc)
 exceptions={r['symbol']for r in reviewed if r['state']=='unresolved'};assert exceptions=={'NXPI.US'}
 tap=next(r for r in reviewed if r['symbol']=='TAP.US');assert tap['program_change']=='increase_and_extension'and 'extension of the duration'in tap['evidence']and 'increase'in tap['evidence']
 tyl=[r for r in reviewed if r['symbol']=='TYL.US'];assert len(tyl)==5
 first=next(r for r in tyl if r['number']==3);march=next(r for r in tyl if r['number']==13);july=next(r for r in tyl if r['number']==38);september=next(r for r in tyl if r['number']==47)
 assert first['authorization_date']is None and march['authorization_date']=='2026-02-03'and march['state']=='historical_authorization_execution'
 assert july['program_change']=='replacement_with_carryover'and july['authorization_date']=='2026-07-24'and 'may continue'in july['evidence']and 'except that'in july['evidence']
 assert september['state']=='historical_authorization_execution'and 'additional $1.5 billion'in september['evidence']
 before=HERE/'native_owner_before/issuer_repurchase_news.py';assert sha(before)==sha(PREVIOUS/'owner_sources/agent/backtest/loaders/issuer_repurchase_news.py')
 parity=read(HERE/'retained_old_reader_parity.json');assert len(parity)==237 and all(r['both_layouts_all_values_exact']for r in parity)
 year=[e for e in original.values()if e['filing_date'].startswith('2026-')];statuses=Counter()
 for e in year:
  r=read(CORPUS/'runtime/corpus'/(e['cik']+'__'+e['accession'])/'result.json');assert r['event']==e;statuses[r['status']]+=1
 year_candidates=[q for q in queue if q['filing_date'].startswith('2026-')];assert len(year_candidates)==49 and {q['accession']for q in year_candidates}==set(records)
 assert {d['event_id'].split('__')[1]for d in docs}=={q['accession']for q in queue if q['filing_date'][:4]in ['2022','2023','2024','2025','2026']}
 native=read(HERE/'native_results.json');assert native['current_public_calls']==973 and native['legacy_event_public_calls']==49 and native['actual_historical_review_admissions']==0 and read(HERE/'native_process_receipt.json')['actual_exit_code']==0
 for p,h in deps.items():assert sha(p)==h,p
 current=[t for t in terms if t['authorization_state']=='current_authorization_disclosure']
 save('lineage_verification.json',dict(status='verified_2026_all_literal_candidates_input_only',previous_sealed_files_verified=len(read(PREVIOUS/'evidence_manifest.json')['files']),prior237final_rows_and_clocks_exact=True,
  source_year_records=len(year),source_year_statuses=dict(statuses),source_ready_nonhit_documents_not_semantically_cleared=statuses['primary_source_ready_for_semantic_review']-49,
  new_reviewed_documents=49,new_states=dict(Counter(r['state']for r in reviewed)),union_reviewed_documents=286,union_states=dict(Counter(t['authorization_state']for t in terms)),union_current_scope_counts=dict(Counter(t['instrument_scope']for t in current)),union_current_approval_dates_unknown=sum(t['authorization_date']is None for t in current),
  exact_term_link_document_fields_checked=fields,exact_date_pairs_checked=datepairs,effectiveness_spans_checked=qualifiers,all49terms_and_relations_within_actual_read_intervals=True,reviewed_interval_characters=sum(sum(x['end']-x['start']for x in p['intervals'])for p in packets),
  semantic_second_labeler_certified=False,remaining_full_window_literal_candidates=0,complete_media_news_coverage=False,actual_historical_review_admissions=0,new_test_executions=73,new_distinct_tests=8,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
 print('2026_ALLCANDIDATE_LINEAGE_VERIFIED',len(year),'source records49newreviews286union',fields,'fields',datepairs,'datepairs')
if __name__=='__main__':main()
