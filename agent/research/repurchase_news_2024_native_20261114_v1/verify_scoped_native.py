"""Validate one additive RJF source-evidence rescope;reuse unchanged54cases."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import pandas as pd
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at
from backtest.loaders.issuer_event_news import issuer_event_news_at
HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def modeled(d,r,t):
 avail=dict(zip(d.event_id,d.available_at));keys=dict(zip(r.link_id,r.event_id));r=r.copy();t=t.copy();r['known_at']=r.event_id.map(avail);t['terms_known_at']=t.link_id.map(lambda k:avail[keys[k]]);return r,t
def main():
 assert not (HERE/'scoped_native_results.json').exists()
 old=read(HERE/'native_results.json');assert old['status']=='verified_2024_reviewed_input_only'and read(HERE/'native_process_receipt.json')['actual_exit_code']==0
 prior=read(HERE/'implementation_freeze.json');deps={**prior['owner_hashes'],**prior['input_hashes']}
 names=['scoped_relations.json','scoped_terms.json','scoped_manual_reviews.json','scoped_union_relations.json','scoped_union_terms.json','review_scope_correction.json','rescope_rjf.py','verify_scoped_native.py']
 deps.update({str(HERE/n):sha(HERE/n)for n in names})
 for p,h in deps.items():assert sha(p)==h,p
 save('scoped_implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_native_rescope_projection=True,files=deps,one_changed_record=48,unchanged_records_reused=54,classification_dates_costs_window_unchanged=True,original_terminal_checks=65))
 for name,scoped in [('relations.json','scoped_relations.json'),('terms.json','scoped_terms.json'),('manual_reviews.json','scoped_manual_reviews.json')]:
  original=read(HERE/name);after=read(HERE/scoped);assert len(original)==len(after)==55
  assert all(a==b for i,(a,b)in enumerate(zip(original,after))if i!=48)
  assert {i for i,(a,b)in enumerate(zip(original,after))if a!=b}=={48}
 a=read(HERE/'terms.json')[48];b=read(HERE/'scoped_terms.json')[48]
 assert all(a[k]==b[k]for k in a if k not in ['terms_known_at','terms_evidence'])
 docs=pd.DataFrame(read(HERE/'documents.json'));links=pd.DataFrame(read(HERE/'scoped_relations.json'));terms=pd.DataFrame(read(HERE/'scoped_terms.json'))
 ud=pd.DataFrame(read(HERE/'union_documents.json'));ul=pd.DataFrame(read(HERE/'scoped_union_relations.json'));ut=pd.DataFrame(read(HERE/'scoped_union_terms.json'));ur,umt=modeled(ud,ul,ut)
 keys={(d['content_sha256'],d['symbol'])for d in read(HERE/'union_documents.json')};q=[q for q in read(PARENT/'review_queue.json')if len(q['symbols'])==1 and (q['content_sha256'],q['symbols'][0])in keys];assert len(q)==172
 bodies={e['content_sha256']:read_capture_bytes(read(Path(e['admission_path']).parent/'primary.receipt.json'))for e in q}
 d=docs.iloc[[48]];r=links.iloc[[48]];t=terms.iloc[[48]];mr,mt=modeled(d,r,t);doc=d.iloc[0];source_at=pd.Timestamp(doc.available_at);review_at=pd.Timestamp(r.known_at.iloc[0]);calls=0
 def query(r,t,at,lookback=30):
  nonlocal calls
  calls+=1;return issuer_repurchase_news_at(d,r,t,bodies,symbol=doc.symbol,as_of=at,lookback_days=lookback)
 assert query(mr,mt,pd.Timestamp(doc.published_at)-pd.Timedelta(nanoseconds=1)).empty
 assert query(mr,mt,source_at-pd.Timedelta(nanoseconds=1)).empty
 assert not query(r,t,source_at).repurchase_terms_known.any()
 out=query(mr,mt,source_at);assert out.repurchase_terms_known.all()and out.authorization_state.iloc[0]=='current_authorization_disclosure'and out.program_change.iloc[0]=='replacement'
 assert not query(r,t,review_at-pd.Timedelta(nanoseconds=1),2000).repurchase_terms_known.any()
 assert query(r,t,review_at,2000).repurchase_terms_known.all()
 delay=mt.copy();delay['terms_known_at']=(source_at+pd.Timedelta(days=1)).isoformat();assert not query(mr,delay,source_at).repurchase_terms_known.any()
 full=issuer_repurchase_news_at(ud,ur,umt,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
 visible=pd.to_datetime(ud.available_at,utc=True).le(source_at);shortd=ud[visible];ids=set(shortd.event_id);shortr=ur[ur.event_id.isin(ids)];keys=set(shortr.link_id)
 short=issuer_repurchase_news_at(shortd,shortr,umt[umt.link_id.isin(keys)],bodies,symbol=doc.symbol,as_of=source_at);calls+=1;pd.testing.assert_frame_equal(full,short,check_exact=True)
 future=set(ud.loc[~visible,'event_id']);changed=umt.copy();mask=changed.link_id.isin(set(ur.loc[ur.event_id.isin(future),'link_id']));changed.loc[mask,'effectiveness_status']='not_classified';changed.loc[mask,'effectiveness_evidence']=None
 perturb=issuer_repurchase_news_at(ud,ur,changed,bodies,symbol=doc.symbol,as_of=source_at);calls+=1;pd.testing.assert_frame_equal(full,perturb,check_exact=True)
 legacy=issuer_event_news_at(d,mr,bodies,symbol=doc.symbol,as_of=source_at);pd.testing.assert_frame_equal(out[legacy.columns],legacy,check_exact=True)
 assert calls==10
 for p,h in deps.items():assert sha(p)==h,p
 save('scoped_native_results.json',dict(status='verified_additive_RJF_rescope',new_native_current_calls=10,new_legacy_event_calls=1,unchanged_original_cases_reused=54,corrected_real_case=1,original_native_projection_retained=True,
  total_current_calls_across_original_and_rescope=old['native_current_public_calls']+10,total_legacy_calls_across_original_and_rescope=old['legacy_event_public_calls']+1,
  actual_historical_review_admissions=0,real_future_rows=int((~visible).sum()),future_truncation_and_terms_perturbation_exact=True,all_old_event_columns_exact=True,new_factor_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
 print('RJF_RESCOPE_NATIVE_VERIFIED10current1legacy54unchangedcasesreused')
if __name__=='__main__':main()
