"""Whole frozen source-candidate frontier audit;no score,zero fill orreturns."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'frontier_audit.json').exists()
 freeze=read(HERE/'implementation_freeze.json');deps={**freeze['owner_hashes'],**freeze['input_hashes'],str(HERE/'frontier_audit.py'):sha(HERE/'frontier_audit.py')}
 for p,h in deps.items():assert sha(p)==h,p
 assert read(HERE/'lineage_verification.json')['remaining_full_window_literal_candidates']==0
 events=read(CORPUS/'manifest.json')['events'];source_statuses=Counter();source_by_year=defaultdict(Counter)
 hashes=read(CORPUS/'terminal_evidence_manifest.json')['files']
 for e in events:
  p=CORPUS/'runtime/corpus'/(e['cik']+'__'+e['accession'])/'result.json';assert sha(p)==hashes[str(p)],p;r=read(p);assert r['event']==e;source_statuses[r['status']]+=1;source_by_year[e['filing_date'][:4]][r['status']]+=1
 docs=read(HERE/'union_documents.json');links=read(HERE/'union_relations.json');terms=read(HERE/'union_terms.json');queue=read(PARENT/'review_queue.json');by_event={d['event_id']:d for d in docs};by_link={r['link_id']:r for r in links}
 assert len(events)==6229 and source_statuses==Counter(primary_source_ready_for_semantic_review=5861,unknown=368)
 assert len(queue)==len(docs)==286 and {(d['content_sha256'],d['symbol'])for d in docs}=={(q['content_sha256'],q['symbols'][0])for q in queue}
 dates=defaultdict(list);current=[t for t in terms if t['authorization_state']=='current_authorization_disclosure']
 for t in current:
  d=by_event[by_link[t['link_id']]['event_id']]
  if t['authorization_date']is not None:dates[(d['issuer_id'],t['authorization_date'])].append(t['link_id'])
 collisions=[dict(issuer_id=k[0],authorization_date=k[1],links=v)for k,v in dates.items()if len(v)>1]
 years=Counter(next(q['filing_date'][:4]for q in queue if q['content_sha256']==d['content_sha256']and q['symbols']==[d['symbol']])for d in docs)
 for p,h in deps.items():assert sha(p)==h,p
 save('frontier_audit.json',dict(status='all_frozen_literal_candidates_reviewed_not_complete_news_or_economics',audited_at=datetime.now(timezone.utc).isoformat(),
  source_records=len(events),source_statuses=dict(source_statuses),source_statuses_by_filing_year={k:dict(v)for k,v in sorted(source_by_year.items())},
  reviewed_literal_candidates=286,reviewed_candidates_by_year=dict(years),candidate_issuers=len({d['issuer_id']for d in docs}),unique_source_sha_symbol_pairs=len({(d['content_sha256'],d['symbol'])for d in docs}),
  ready_nonhit_records_not_semantically_reviewed=5861-286,unresolved_source_records=368,union_states=dict(Counter(t['authorization_state']for t in terms)),
  current_disclosures=len(current),current_approval_dates_unknown=sum(t['authorization_date']is None for t in current),current_same_issuer_known_date_collisions=collisions,
  exact_hash_uniqueness_is_not_economic_event_dedup=True,semantic_second_labeler_certified=False,independent_economic_episodes_certified=False,
  complete_source_feed_or_no_news_absence_certified=False,actual_historical_review_admissions=0,remaining_literal_candidates=0,
  next_gate='Pin source-based feature rules,explicit time/coverage/missingness and economic-episode dedup;only then Registry/factor_analysis and supportedSignalEngine/nativeaccounts. Do not zero-fill unreviewed nonhits or unknown captures as no news.',
  new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False))
 print('FRONTIER_VERIFIED6229records286reviews368unknownsources',len(collisions),'known-datecollisiongroups')
if __name__=='__main__':main()
