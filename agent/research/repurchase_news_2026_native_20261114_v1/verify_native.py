"""Actual native2025source projection;issuer batches plus full-union probes."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,xml.etree.ElementTree as ET,importlib.util
from collections import Counter
import pandas as pd
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.sec_policy_documents import admit_policy_document
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at
from backtest.loaders.issuer_event_news import issuer_event_news_at
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PREVIOUS=HERE.parent/'repurchase_news_2025_native_20261114_v1'
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def modeled(d,r,t):
 avail=dict(zip(d.event_id,d.available_at));keys=dict(zip(r.link_id,r.event_id));r=r.copy();t=t.copy();r['known_at']=r.event_id.map(avail);t['terms_known_at']=t.link_id.map(lambda k:avail[keys[k]]);return r,t
def main():
 assert not (HERE/'native_results.json').exists()
 previous=read(PREVIOUS/'implementation_freeze.json');allhash={**previous['owner_hashes'],**previous['input_hashes']}
 paths=['agent/backtest/loaders/issuer_repurchase_news.py','agent/backtest/loaders/issuer_repurchase_news.md','agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_policy_news.py','agent/backtest/loaders/sec_policy_documents.py','agent/backtest/loaders/source_archive.py','agent/tests/test_issuer_repurchase_news.py','agent/tests/test_repurchase_effectiveness.py','agent/tests/test_issuer_event_news.py','agent/tests/test_issuer_policy_news.py']
 owners={str(ROOT/p):sha(ROOT/p)for p in paths}
 changed={'issuer_repurchase_news.py','issuer_repurchase_news.md','test_repurchase_effectiveness.py'}
 for p,h in owners.items():
  if Path(p).name not in changed:assert h==allhash[p],p
 assert sha(HERE/'native_owner_before/issuer_repurchase_news.py')==allhash[str(ROOT/'agent/backtest/loaders/issuer_repurchase_news.py')]
 counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']};assert counts==dict(tests=73,failures=0,errors=0,skipped=0)
 assert read(HERE/'checks_process_receipt.json')['actual_exit_code']==0
 for previousdir in [PARENT,PREVIOUS]:
  for p,h in read(previousdir/'evidence_manifest.json')['files'].items():
   if str(p).startswith(str(previousdir)+'/'):assert sha(p)==h,p
 deps=read(HERE/'input_dependencies.json')
 for name in ['documents.json','relations.json','terms.json','manual_reviews.json','union_documents.json','union_relations.json','union_terms.json','review_summary.json','reading_packets.json','required_checks.xml','required_checks.log','checks_process_receipt.json','native_extension_requirement.json']:deps[str(HERE/name)]=sha(HERE/name)
 for p in list(HERE.glob('*.py'))+list(HERE.glob('*plan*.json'))+[HERE/'protocol.json',HERE/'native_owner_before/issuer_repurchase_news.py']:owners[str(p)]=sha(p)
 for p,h in deps.items():assert sha(p)==h,p
 save('implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_native_projection=True,owner_hashes=owners,input_hashes=deps,JUnit=counts,new_distinct_tests=8,new_test_executions=73,projection_contract='All49individual boundaries and same-issuer future truncation/perturbation;3whole-union-vs-issuer probes;3old-clockprefix-vs-appended comparisons;no strategy/returns'))
 meta={(e['cik'],e['accession']):e for e in read(CORPUS/'manifest.json')['events']};corpushashes=read(CORPUS/'terminal_evidence_manifest.json')['files'];keys={(d['content_sha256'],d['symbol'])for d in read(HERE/'union_documents.json')};items=[q for q in read(PARENT/'review_queue.json')if len(q['symbols'])==1 and (q['content_sha256'],q['symbols'][0])in keys];assert len(items)==286
 bodies={};proofs=[]
 for item in items:
  directory=Path(item['admission_path']).parent
  for p in directory.iterdir():
   if p.is_file():assert sha(p)==corpushashes[str(p)],p
  header=read_capture_bytes(read(directory/'header.receipt.json'));body=read_capture_bytes(read(directory/'primary.receipt.json'));proof=admit_policy_document(header,body,event=meta[(item['cik'],item['accession'])],allow_exact_coregistrant=True);assert proof==read(item['admission_path']);bodies[proof['document_sha256']]=body
  proofs.append(dict(accession=item['accession'],content_sha256=proof['document_sha256'],original_source_replay_exact=True,source_has_multiple_filers=proof['source_has_multiple_filers'],target_is_sole_document_subject_certified=proof['target_is_sole_document_subject_certified']))
 save('original_source_replay.json',proofs)
 d=pd.DataFrame(read(HERE/'documents.json'));r=pd.DataFrame(read(HERE/'relations.json'));t=pd.DataFrame(read(HERE/'terms.json'));mr,mt=modeled(d,r,t)
 ud=pd.DataFrame(read(HERE/'union_documents.json'));ul=pd.DataFrame(read(HERE/'union_relations.json'));ut=pd.DataFrame(read(HERE/'union_terms.json'));ur,umt=modeled(ud,ul,ut)
 batches={}
 for symbol in d.symbol.unique():
  sd=ud[ud.symbol.eq(symbol)];sr=ur[ur.event_id.isin(set(sd.event_id))];st=umt[umt.link_id.isin(set(sr.link_id))];batches[symbol]=(sd,sr,st)
 calls=legacy_calls=0;cases=[];full_probes=[]
 for i,doc in d.iterrows():
  di=d.iloc[[i]];ri=r.iloc[[i]];ti=t.iloc[[i]];rm=mr.iloc[[i]];tm=mt.iloc[[i]];clock=pd.Timestamp(doc.available_at);review_at=pd.Timestamp(ri.known_at.iloc[0])
  def query(rr,tt,at,lookback=30):
   nonlocal calls
   calls+=1;return issuer_repurchase_news_at(di,rr,tt,bodies,symbol=doc.symbol,as_of=at,lookback_days=lookback)
  assert query(rm,tm,pd.Timestamp(doc.published_at)-pd.Timedelta(nanoseconds=1)).empty
  assert query(rm,tm,clock-pd.Timedelta(nanoseconds=1)).empty
  assert not query(ri,ti,clock).repurchase_terms_known.any()
  observed=query(rm,tm,clock);row=observed.iloc[0];assert row.repurchase_terms_known and row.authorization_state==ti.authorization_state.iloc[0]and row.effectiveness_status==ti.effectiveness_status.iloc[0]
  assert not query(ri,ti,review_at-pd.Timedelta(nanoseconds=1),2000).repurchase_terms_known.any()
  assert query(ri,ti,review_at,2000).repurchase_terms_known.all()
  delay=tm.copy();delay['terms_known_at']=(clock+pd.Timedelta(days=1)).isoformat();delayed=query(rm,delay,clock);assert not delayed.repurchase_terms_known.any()and delayed.effectiveness_status.isna().all()
  legacy=issuer_event_news_at(di,rm,bodies,symbol=doc.symbol,as_of=clock);legacy_calls+=1;pd.testing.assert_frame_equal(observed[legacy.columns],legacy,check_exact=True)
  sd,sr,st=batches[doc.symbol];full=issuer_repurchase_news_at(sd,sr,st,bodies,symbol=doc.symbol,as_of=clock);calls+=1
  visible=pd.to_datetime(sd.available_at,utc=True).le(clock);shortd=sd[visible];shortr=sr[sr.event_id.isin(set(shortd.event_id))];shortt=st[st.link_id.isin(set(shortr.link_id))];short=issuer_repurchase_news_at(shortd,shortr,shortt,bodies,symbol=doc.symbol,as_of=clock);calls+=1;pd.testing.assert_frame_equal(full,short,check_exact=True)
  future=set(sd.loc[~visible,'event_id']);changed=st.copy();mask=changed.link_id.isin(set(sr.loc[sr.event_id.isin(future),'link_id']));changed.loc[mask,'effectiveness_status']='not_classified';changed.loc[mask,'effectiveness_evidence']=None
  perturb=issuer_repurchase_news_at(sd,sr,changed,bodies,symbol=doc.symbol,as_of=clock);calls+=1;pd.testing.assert_frame_equal(full,perturb,check_exact=True)
  if i in [0,24,48]:
   globalout=issuer_repurchase_news_at(ud,ur,umt,bodies,symbol=doc.symbol,as_of=clock);calls+=1;pd.testing.assert_frame_equal(globalout,full,check_exact=True);full_probes.append(dict(index=i,symbol=doc.symbol,full_union_rows=len(ud),whole_union_equals_issuer_batch=True))
  cases.append(dict(index=i,symbol=doc.symbol,accession=read(HERE/'manual_reviews.json')[i]['accession'],source_at=clock.isoformat(),actual_review_at=review_at.isoformat(),state=row.authorization_state,instrument_scope=row.instrument_scope,effectiveness_status=row.effectiveness_status,actual_historical_review_admitted=False,issuer_rows=len(sd),real_future_same_issuer_rows=int((~visible).sum()),future_prefix_and_perturbation_exact=True,legacy_columns_exact=True))
 assert calls==493 and legacy_calls==49
 # Direct whole-table append invariance at three prior real source clocks.
 oldd=ud.iloc[:237];oldr=ur[ur.event_id.isin(set(oldd.event_id))];oldt=umt[umt.link_id.isin(set(oldr.link_id))];oldprobes=[]
 for i in [0,118,236]:
  doc=oldd.iloc[i];clock=pd.Timestamp(doc.available_at);before=issuer_repurchase_news_at(oldd,oldr,oldt,bodies,symbol=doc.symbol,as_of=clock);after=issuer_repurchase_news_at(ud,ur,umt,bodies,symbol=doc.symbol,as_of=clock);calls+=2;pd.testing.assert_frame_equal(before,after,check_exact=True);oldprobes.append(dict(index=i,symbol=doc.symbol,old_rows=237,new_rows=286,as_of=clock.isoformat(),all_columns_and_values_exact=True))
 assert calls==499
 # All237old real cases through retained pre-extension/current modules,
 # both optional and original schemas;no numerical/code layout retcon.
 spec=importlib.util.spec_from_file_location('retained_repurchase_65case_owner',HERE/'native_owner_before/issuer_repurchase_news.py');retained=importlib.util.module_from_spec(spec);spec.loader.exec_module(retained)
 parity=[];old_calls=0
 for i,doc in oldd.iterrows():
  di=oldd.loc[[i]];ri=oldr[oldr.event_id.eq(doc.event_id)];ti=oldt[oldt.link_id.isin(set(ri.link_id))];clock=pd.Timestamp(doc.available_at)
  for table in [ti,ti.drop(columns=['effectiveness_status','effectiveness_evidence'])]:
   before=retained.issuer_repurchase_news_at(di,ri,table,bodies,symbol=doc.symbol,as_of=clock);old_calls+=1
   after=issuer_repurchase_news_at(di,ri,table,bodies,symbol=doc.symbol,as_of=clock);calls+=1;pd.testing.assert_frame_equal(before,after,check_exact=True)
  parity.append(dict(event_id=doc.event_id,symbol=doc.symbol,both_layouts_all_values_exact=True))
 assert calls==973 and old_calls==474
 save('retained_old_reader_parity.json',parity)
 for p,h in {**owners,**deps}.items():assert sha(p)==h,p
 save('native_cases.json',cases);save('whole_union_probes.json',full_probes);save('old_clock_append_probes.json',oldprobes)
 save('native_results.json',dict(status='verified_2026_reviewed_input_only',source_original_replays=286,new_reviewed_documents=49,prior_source_documents=237,current_public_calls=calls,legacy_event_public_calls=legacy_calls,new_retained_old_module_calls=old_calls,old_real_cases_exact=237,
  per_issuer_boundary_future_cases=49,cases_with_real_future_same_issuer_rows=sum(c['real_future_same_issuer_rows']>0 for c in cases),whole_union_vs_issuer_probe_cases=3,old_clock_append_probe_cases=3,
  actual_historical_review_admissions=0,current_checks_passed=73,new_distinct_tests=8,new_test_executions=73,new_states=dict(Counter(c['state']for c in cases)),remaining_literal_candidates=0,full_news_coverage=False,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
 print('NATIVE2026VERIFIED',calls,'current',legacy_calls,'legacy49newcases3wholeunion3oldappend237oldparity',dict(Counter(c['state']for c in cases)))
if __name__=='__main__':main()
