"""Reconcile reviewed source/terms lineage separately from native projection."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import hashlib,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
PREVIOUS=HERE.parent/'repurchase_news_2023_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'lineage_verification.json').exists()
 freeze=read(HERE/'implementation_freeze.json');deps={**freeze['owner_hashes'],**freeze['input_hashes'],str(HERE/'verify_lineage.py'):sha(HERE/'verify_lineage.py'),str(HERE/'scoped_implementation_freeze.json'):sha(HERE/'scoped_implementation_freeze.json')}
 deps.update(read(HERE/'scoped_implementation_freeze.json')['files'])
 for p,h in deps.items():assert sha(p)==h,p
 assert sha(HERE/'native_owner_before/issuer_repurchase_news.py')==read(HERE/'protocol.json')['native_owner_before'][str(ROOT/'agent/backtest/loaders/issuer_repurchase_news.py')]
 assert sha(HERE/'native_owner_before/issuer_repurchase_news.py')==sha(PREVIOUS/'owner_sources/agent/backtest/loaders/issuer_repurchase_news.py')
 sealed_counts={}
 for directory in [PARENT,PREVIOUS]:
  files=read(directory/'evidence_manifest.json')['files'];local={p:h for p,h in files.items()if str(p).startswith(str(directory)+'/')}
  for p,h in local.items():assert sha(p)==h,p
  sealed_counts[directory.name]=len(local)
 assert sha(CORPUS/'terminal_evidence_manifest.json')=='32565ec4993b24f9776d7bce7a9326da21236f435ca49d446e136ecbf69d90bc'
 docs=read(HERE/'union_documents.json');links=read(HERE/'scoped_union_relations.json');terms=read(HERE/'scoped_union_terms.json')
 assert len(docs)==len(links)==len(terms)==172 and len({r['event_id']for r in docs})==172
 # The prior review ledger is reused byte-value exactly,including actual clocks
 # and all unknowns;only additive new source rows are permitted.
 for rows,filename in [(docs,'union_documents.json'),(links,'union_relations.json'),(terms,'union_terms.json')]:assert rows[:117]==read(PREVIOUS/filename)
 original={(e['cik'],e['accession']):e for e in read(CORPUS/'manifest.json')['events']}
 queue=read(PARENT/'review_queue.json');by_event={d['event_id']:d for d in docs};by_link={r['link_id']:r for r in links}
 plans={r['i']:r for p in HERE.glob('review_plan_*.json')for r in read(p)};assert set(plans)==set(range(55))
 reviewed=read(HERE/'scoped_manual_reviews.json');records={r['accession']:r for r in reviewed};new_ids={d['event_id']for d in read(HERE/'documents.json')}
 checked_fields=date_pairs=effect_spans=0
 for term in terms:
  link=by_link[term['link_id']];doc=by_event[link['event_id']]
  match=next(q for q in queue if q['content_sha256']==doc['content_sha256']and q['symbols']==[doc['symbol']])
  meta=original[(match['cik'],match['accession'])];source=read(match['admission_path']);text=source['visible_text']
  assert doc['issuer_id']=='cik:'+meta['cik']and doc['published_at']==meta['published_at']and doc['available_at']==meta['modeled_available_at']
  assert doc['source_url']==source['source_url']and doc['content_sha256']==source['document_sha256']
  assert link['symbol']==doc['symbol']and link['issuer_id']==doc['issuer_id']and link['version_id']==doc['version_id']
  assert link['identity_evidence']in text and term['terms_evidence']in link['relation_evidence']and term['terms_evidence']in text
  if doc['event_id']in new_ids:
   r=records[meta['accession']];p=plans[r['number']]
   assert text[r['exact_review_span_start']:r['exact_review_span_end']]==r['evidence']==term['terms_evidence']
   assert term['authorization_state']==r['state']==p['state']and term['program_change']==r['program_change']==p['change']
   assert term['instrument_scope']==r['instrument_scope']==p['scope']
   assert not r['quantity_or_cap_amount_parsed']and not r['execution_completed_certified']and not r['security_class_purchase_certified']
   assert link['known_at']==r['reviewed_at']==term['terms_known_at']
  for field,label in [('authorization_date','authorization_date_text'),('effective_date','effective_date_text')]:
   if term[field]is None:assert term[label]is None
   else:
    assert term[label]in term['terms_evidence'];assert datetime.strptime(term[label],'%B %d, %Y').date().isoformat()==term[field];date_pairs+=1
  if term['effectiveness_status']=='not_classified':assert term['effectiveness_evidence']is None
  else:assert term['effectiveness_evidence']in term['terms_evidence'];effect_spans+=1
  assert term['completion_status']=='not_certified';checked_fields+=len(term)+len(link)+len(doc)
 year=[e for e in original.values()if e['filing_date'].startswith('2024-')];statuses=Counter()
 for e in year:
  r=read(CORPUS/'runtime/corpus'/(e['cik']+'__'+e['accession'])/'result.json');assert r['event']==e;statuses[r['status']]+=1
 year_candidates=[q for q in queue if q['filing_date'].startswith('2024-')];assert len(year_candidates)==55
 assert {r['accession']for r in reviewed}=={q['accession']for q in year_candidates}
 assert {r['event_id'].split('__')[1]for r in docs}=={q['accession']for q in queue if q['filing_date'][:4]in ['2022','2023','2024']}
 exceptions=[r for r in reviewed if r['state']=='unresolved'];assert len(exceptions)==1 and exceptions[0]['symbol']=='NXPI.US'
 extension=[r for r in reviewed if r['program_change']=='extension'];assert {r['symbol']for r in extension}=={'EQT.US','KIM.US'}
 kim=next(r for r in extension if r['symbol']=='KIM.US');eqt=next(r for r in extension if r['symbol']=='EQT.US')
 assert eqt['authorization_date']=='2024-12-18'and eqt['instrument_scope']=='issuer_share_program_unspecified'
 assert kim['source_multiple_filers']and kim['instrument_scope']=='common_equity'and kim['authorization_date']is None
 assert 'remains available'in kim['evidence']and 'Preferred Stock'not in kim['evidence']and 'Kimco Realty Corporation (the “Company”)'in kim['relation_evidence']
 tmus=next(r for r in reviewed if r['symbol']=='TMUS.US');assert 'reduced by the amount of any cash dividends'in tmus['evidence']
 agilent=next(r for r in reviewed if r['symbol']=='A.US');assert agilent['effective_date']is None and 'or the date'in agilent['evidence']
 extras=[read(HERE/f)for f in ['kimco_additional_reading.json','tmus_additional_reading.json']]
 for x in extras:
  match=next(q for q in queue if q['accession']==x['accession']);text=read(match['admission_path'])['visible_text'];assert text[x['start']:x['end']]==x['text']
 packets=read(HERE/'reading_packets.json')
 for r in reviewed:
  ranges=[(x['start'],x['end'])for x in packets[r['number']]['intervals']]+[(x['start'],x['end'])for x in extras if x['accession']==r['accession']];merged=[]
  for a,b in sorted(ranges):
   if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
   else:merged.append([a,b])
  assert all(any(a<=start and b>=end for a,b in merged)for start,end in [(r['exact_review_span_start'],r['exact_review_span_end']),(r['relation_span_start'],r['relation_span_end'])])
 assert read(HERE/'scoped_native_results.json')['status']=='verified_additive_RJF_rescope'
 assert read(HERE/'scoped_native_process_receipt.json')['actual_exit_code']==0
 native=read(HERE/'native_results.json');assert native['actual_historical_review_admissions']==0 and native['native_current_public_calls']==784
 assert read(HERE/'native_process_receipt.json')['actual_exit_code']==0
 for p,h in deps.items():assert sha(p)==h,p
 current=[t for t in terms if t['authorization_state']=='current_authorization_disclosure']
 save('lineage_verification.json',dict(status='verified_2024_complete_candidate_year_input_only',prior_sealed_local_files_verified=sealed_counts,prior117review_rows_and_clocks_exact=True,retained_pre_extension_owner_exact=True,
  source_year_records=len(year),source_year_statuses=dict(statuses),reviewed_candidate_year=55,source_ready_nonhit_documents_not_semantically_cleared=statuses['primary_source_ready_for_semantic_review']-55,
  new_reviewed_documents=55,new_states=dict(Counter(r['state']for r in reviewed)),union_reviewed_documents=172,union_states=dict(Counter(t['authorization_state']for t in terms)),
  union_current_scope_counts=dict(Counter(t['instrument_scope']for t in current)),union_current_approval_dates_unknown=sum(t['authorization_date']is None for t in current),
  exact_term_link_document_fields_checked=checked_fields,exact_date_pairs_checked=date_pairs,effectiveness_spans_checked=effect_spans,
  reviewed_frozen_interval_characters=sum(sum(x['end']-x['start']for x in p['intervals'])for p in read(HERE/'reading_packets.json')),extra_reading_intervals=[dict(accession=x['accession'],characters=x['end']-x['start'])for x in extras],all_final_terms_and_relations_within_read_intervals=True,original_broad_RJF_ledger_preserved=True,
  semantic_second_labeler_certified=False,remaining_full_window_literal_candidates=114,complete_media_news_coverage=False,actual_historical_review_admissions=0,
  new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
 print('2024_LINEAGE_VERIFIED',len(year),'source records55newreviews',checked_fields,'fields',date_pairs,'datepairs')
if __name__=='__main__':main()
