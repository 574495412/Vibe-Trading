from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
import hashlib,json
import pandas as pd
import exchange_calendars as xcals
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.repurchase_calendar import repurchase_notice_calendar
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'context.json').exists();p=read(HERE/'protocol.json');parent=HERE.with_name('repurchase_calendar_native_20261114_v1');cohort=Path(p['inputs']['clock_cohort']['path']);assert read(cohort/'checks_v2_process_receipt.json')['actual_exit_code']==0
 assert sha(parent/'protocol.json')==p['parent_protocol']['sha256']
 original=read(parent/'protocol.json')
 for key in ['notification','identity','clocks','execution','sizing','missing','account','target','promotion','no_rescue']:assert p[key]==original[key],key
 assert sha(cohort/'evidence_manifest.json')==p['inputs']['clock_cohort']['sha256']
 for f,h in read(cohort/'evidence_manifest.json')['files'].items():assert sha(f)==h,f
 ledger=Path(p['inputs']['ledger']['path']);rules=Path(p['inputs']['rules']['path']);corpus=Path(p['inputs']['corpus']['path'])
 for key in ['ledger','rules']:
  path=Path(p['inputs'][key]['path']);assert sha(path/'evidence_manifest.json')==p['inputs'][key]['sha256']
  for f,h in read(path/'evidence_manifest.json')['files'].items():assert sha(f)==h,f
 assert sha(corpus/'terminal_evidence_manifest.json')==p['inputs']['corpus']['sha256']
 docs=read(ledger/'union_documents.json');relations=read(ledger/'union_relations.json');terms=read(ledger/'union_terms.json');meta=read(corpus/'manifest.json')['events'];corpusfiles=read(corpus/'terminal_evidence_manifest.json')['files']
 sources=[];bodies={};deps={str(ledger/n):sha(ledger/n)for n in ['union_documents.json','union_relations.json','union_terms.json','evidence_manifest.json']};overrides=read(cohort/'verified_clock_overrides.json');assert len(overrides)==274
 for n in ['verified_clock_overrides.json','verification.json','evidence_manifest.json']:deps[str(cohort/n)]=sha(cohort/n)
 for event in meta:
  directory=corpus/'runtime/corpus'/(event['cik']+'__'+event['accession']);result=read(directory/'result.json');assert sha(directory/'result.json')==corpusfiles[str(directory/'result.json')]
  sources.append(dict(source_id=event['cik']+'__'+event['accession'],symbols=event['symbols'],published_at=event['published_at'],available_at=event['modeled_available_at'],status=result['status'],filing_date=event['filing_date']))
 old_sources=read(parent/'source_records.json');assert sources==old_sources
 applied=[]
 for source in sources:
  if source['source_id']not in overrides:continue
  proof=overrides[source['source_id']];assert source['published_at']is None and source['available_at']is None
  assert proof['source_clock_verified']and not proof['source_semantics_admitted']
  source.update(published_at=proof['published_at'],available_at=proof['available_at']);applied.append(source['source_id'])
 assert len(applied)==274
 for before,after in zip(old_sources,sources):
  assert {k:v for k,v in before.items()if k not in ['published_at','available_at']}=={k:v for k,v in after.items()if k not in ['published_at','available_at']}
 save('clock_application_audit.json',dict(applied=274,source_status_and_other_fields_exact=True,semantic_rows_changed=0,positive_notifications_changed=0,original_source_records_modified=0))
 needed={d['content_sha256']for d in docs}
 queue=read(HERE.parent/'repurchase_news_source_native_20261114_v1/review_queue.json')
 for q in queue:
  receipt=Path(q['admission_path']).parent/'primary.receipt.json';assert sha(receipt)==corpusfiles[str(receipt)];body=read_capture_bytes(read(receipt));assert hashlib.sha256(body).hexdigest()==q['content_sha256'];bodies[q['content_sha256']]=body
 assert set(bodies)==needed
 accounts=read(p['inputs']['baseline_accounts']['path']);baseline_rows={cost:next(r for r in accounts if r['key']=='recent_monthly_baseline_'+cost+'_zero')for cost in ['standard','stress']}
 for row in baseline_rows.values():
  run=Path(row['run_dir'])
  for n in ['config.json','code/signal_engine.py','data_bridge.yaml']:deps[str(run/n)]=sha(run/n)
  import yaml
  for entry in yaml.safe_load((run/'data_bridge.yaml').read_text())['sources']:deps[entry['path']]=sha(entry['path'])
 paths=['agent/backtest/loaders/repurchase_calendar.py','agent/src/quantlib/repurchase_calendar.py','agent/backtest/loaders/issuer_repurchase_news.py','agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_policy_news.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/base.py','agent/backtest/runner.py','agent/tests/test_repurchase_calendar.py','agent/tests/test_issuer_repurchase_news.py','agent/tests/test_repurchase_effectiveness.py']
 paths+=['agent/backtest/loaders/sec_policy_documents.py','agent/tests/test_sec_policy_source_clock.py']
 owners={str(ROOT/x):sha(ROOT/x)for x in paths};owners.update({str(x):sha(x)for x in HERE.glob('*.py')});owners[str(HERE/'protocol.json')]=sha(HERE/'protocol.json');deps[str(cohort/'checks_v2.xml')]=sha(cohort/'checks_v2.xml');deps[str(cohort/'checks_v2.log')]=sha(cohort/'checks_v2.log')
 save('implementation_freeze_v2.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_notice_projection_and_accounts=True,owner_hashes=owners,input_hashes=deps))
 d=pd.DataFrame(docs);r=pd.DataFrame(relations);t=pd.DataFrame(terms);cal=xcals.get_calendar('XNYS');days=cal.sessions_in_range('2022-01-03','2026-09-30')
 actual=repurchase_notice_calendar(d,r,t,bodies,sources,days);assert not actual['notices']
 result=repurchase_notice_calendar(d,r,t,bodies,sources,days,counterfactual_review_clock=True)
 count=sum(map(len,result['notices'].values()));assert count==250,count
 assert not result['unplaced_uncertainty']
 assert result['notices']==read(parent/'context.json')['notices']
 save('context.json',result);save('source_records.json',sources);save('baseline_runs.json',baseline_rows)
 probes=[]
 for end in ['2023-12-29','2024-12-31','2025-12-31']:
  prefixdays=days[days<=pd.Timestamp(end)];clock=cal.session_close(pd.Timestamp(end));changed=t.copy();future=pd.to_datetime(d.available_at,utc=True).gt(clock);keys=set(r.loc[r.event_id.isin(set(d.loc[future,'event_id'])),'link_id']);mask=changed.link_id.isin(keys);changed.loc[mask,'authorization_state']='historical_authorization_execution';changed.loc[mask,'program_change']='not_current'
  altered=repurchase_notice_calendar(d,r,changed,bodies,sources,prefixdays,counterfactual_review_clock=True)
  shortdocs=d[~future];shortr=r[r.event_id.isin(set(shortdocs.event_id))];shortt=t[t.link_id.isin(set(shortr.link_id))];shortsources=[s for s in sources if s['available_at']is None or pd.Timestamp(s['available_at'])<=clock];short=repurchase_notice_calendar(shortdocs,shortr,shortt,bodies,shortsources,prefixdays,counterfactual_review_clock=True)
  for key in ['notices','uncertainty','decision_closes']:
   expected={day:v for day,v in result[key].items()if day<=end};assert altered[key]==short[key]==expected,key
  probes.append(dict(cutoff=end,future_documents=int(future.sum()),future_sources=len(sources)-len(shortsources),unplaced_sources_excluded_from_temporal_claims=len(result['unplaced_uncertainty']),real_reprojections=2,notification_and_uncertainty_prefix_exact=True))
 save('prefix_checks.json',probes)
 save('prepared.json',dict(status='native_sparse_context_source_clocks_placed_semantics_unknown',notifications=count,actual_historical_admitted_notifications=0,uncertain_updates=sum(map(len,result['uncertainty'].values())),unplaced_source_clocks=len(result['unplaced_uncertainty']),counterfactual_review_clock=True,complete_news_coverage=False,source_corpus_records=len(sources),core_Registry_definitions=99,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 for path,h in {**owners,**deps}.items():assert sha(path)==h,path
 print('CONTEXT_PREPARED',count,'positive notices',sum(map(len,result['uncertainty'].values())),'uncertaintyupdates3realprefixpairs')
if __name__=='__main__':main()
