"""Seal native completion, unchanged controls, original-source clocks and negatives."""
from pathlib import Path
from fractions import Fraction
from bs4 import BeautifulSoup
from collections import Counter
import re,hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
 assert not (HERE/'evidence_manifest.json').exists();cache={}
 def sha(path):
  p=Path(path);s=p.stat();key=s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns
  if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['seal.log','evidence_manifest.json']}
 byhash={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for p,h in mapping.items():
   if Path(p).exists() and sha(p)==h:refs[p]=h
   else:
    version=byhash.get(h);assert version,('Missing exact source version',p,h)
    refs[version]=h;versions.append(dict(original_path=p,expected_sha256=h,exact_archive=version))
 old=HERE.parent/'us_insider_patterns_native_20261112_v1';r=read(HERE/'results.json');out=HERE/'runtime/accounts_v1';prep=read(HERE/'runtime/inputs_reconciled/prepared.json');p=read(HERE/'protocol.json');extension=read(HERE/'native_extension_plan.json')
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 for mapping in [p['inputs'],prep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],read(HERE/'implementation_freeze.json')['source_hashes'],read(out/'batch_manifest.json')['source_hashes'],extension['old_native_source_hashes'],read(HERE/'workflow_owners.json')['source_hashes']]:add(mapping)
 assert sha(old/'evidence_manifest.json')==extension['prior_study_manifest_sha256']
 oldresult=read(old/'results.json');assert len(oldresult['failed_accounts'])==2
 for a in oldresult['failed_accounts']:
  run=Path(a['run_dir']);assert read(run/'state.json')['status']=='failed' and read(run/'bench_readback.json')==[]
  assert not (run/'artifacts/equity.csv').exists()
  for q in [run/'state.json',run/'backtest_tool_receipt.json',run/'bench_readback.json']:refs[str(q)]=sha(q)
 assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8 and not r['failed_accounts']
 assert len(r['matched_baseline_checks'])==2 and len(r['prior_six_complete_financial_paths_exact'])==6 and all(x['equity_positions_targets_fills_cash_claims_actions_exact'] for x in r['prior_six_complete_financial_paths_exact'])
 assert r['isolated_artifacts_disabled']==9 and r['selected_new_candidate'] is None
 assert not any(a['meets_50_25'] for a in r['accounts']) and not any(a['passed'] for a in r['predictive_gates'])
 assert r['old_two_UNKNOWN_retained'] and r['new_factor_diagnostics']==0 and r['reused_unique_factor_diagnostics']==15
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
  for a in r['accounts']:
   run=Path(a['run_dir']);assert a['complete'] and read(run/'state.json')['status']=='success'
   assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
   assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=? AND bench_type=? AND run_dir=?',(a['artifact_id'],'initial',str(run))).fetchone()[0]==1
   pr=read(run/'research_provenance.json')
   for name,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/name)==pr[key]
   assert pr['source_hashes']==read(out/'batch_manifest.json')['source_hashes']
 assert len(r['BDX_entitlement_checks'])==2 and sorted(a['parent_quantity'] for a in r['BDX_entitlement_checks'])==[4,5]
 assert all(a['whole_child_quantity']==0 and a['unknown_fractional_proceeds_locked'] for a in r['BDX_entitlement_checks'])
 assert '93 passed' in (HERE/'tests.log').read_text() and '9 failed, 81 passed' in (HERE/'tests_initial.log').read_text()
 correction=read(HERE/'validation_corrections.json');assert correction['financial_batch_runs']==1 and correction['no_strategy_signal_or_financial_parameter_change']
 assert sha(HERE/'evaluate.py')==correction['evaluation_source_sha256'] and sha(HERE/'evaluate_final.log')==correction['final_evaluation_log_sha256']
 for name in correction['preserved_failures']:assert (HERE/name).exists()
 capture=read(HERE/'source_receipts.json');assert len(capture)==5
 for row in capture+[read(HERE/'fraction_terms_receipt.json')]:assert row['status']==200 and sha(row['path'])==row['sha256'];refs[row['path']]=row['sha256']
 event=read(HERE/'admitted_event.json');body=' '.join(BeautifulSoup((HERE/'runtime/reference/sec_completion.html').read_bytes(),'html.parser').get_text(' ',strip=True).split())
 matched=re.findall(r'was converted into the right to receive ([0-9.]+) shares',body);assert matched==['0.135343148384084']
 assert Fraction(matched[0])==Fraction(event['stock_ratio_numerator'],event['stock_ratio_denominator'])
 sources={Path(a['path']).name:a for a in capture};assert event['completion_clock_sha256']==sources['sec_index.html']['sha256'] and event['due_bill_notice_sha256']==sources['issuer_due_bills.pdf']['sha256']
 assert event['completion_available_at']=='2026-02-09T21:18:11+00:00' and event['parent_retained'] and event['kind']=='distribution' and event['amount']==0
 assert event['pay_date'] is event['actual_cash_amount'] is None and not event['broker_delivery_certified']
 admitted=read(HERE/'input_admission_verification.json');assert admitted['single_config_event_replaced'] and admitted['all_other_config_fields_exact'] and admitted['unchanged_quote_files']==503
 for row in admitted['links']:assert sha(row['source'])==sha(row['path'])==row['sha256'];refs[row['source']]=row['sha256']
 for row in read(HERE/'source_version_archives.json'):assert sha(row['exact_archive'])==row['sha256'];refs[row['exact_archive']]=row['sha256']
 screen=read(HERE/'screen_summary.json');assert screen['calls']==0 and screen['reused_native_diagnostic_calls']==15 and screen['diagnostic_results']==read(old/'screen_summary.json')['diagnostic_results']
 counters=Counter(x['tool'] for x in read(out/'tool_receipts.json'));assert sum(n for k,n in counters.items() if 'link' in k)==8,counters
 assert read(out/'completion.json')['attempts']==read(out/'completion.json')['tool_success']==8 and not read(out/'completion.json')['source_drift']
 milestone=read(HERE/'milestones.json');assert milestone['native_source_integer_children_delivered']==0 and milestone['native_fractional_cash_payments_created']==0 and not milestone['goal_complete']
 progress=HERE.parent/'multifactor_50_rd_20261111_v1/progress_insider_bdx_completion_20261112.json';assert read(progress)['milestones_sha256']==sha(HERE/'milestones.json');refs[str(progress)]=sha(progress)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_prior_source_versions=versions,research_batch_complete=True,broader_goal_complete=False,new_native_accounts=8,actual_initial_benches=8,prior_complete_financial_paths_exact=6,newly_completed_source_accounts=2,old_UNKNOWN_records_preserved=2,tests_passed=93,original_source_captures=6,unchanged_quote_and_score_files=503,new_registry_definitions=0,new_factor_analysis_calls=0,reused_unique_factor_diagnostics=15,source_and_blend_failed_50_25=True,original_predictive_rejection_retained=True,native_positive_whole_child_execution_observed=False,positive_whole_and_partial_child_sales_unit_tested=True,unknown_fractional_proceeds_not_paid_or_spendable=True,default_and_old_contracts_checked_by_six_exact_US_accounts=True,independent_oos=False,broker_delivery_and_actual_fractional_receipts_certified=False,production_eligible=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0))
 print('SEALED_NATIVE_BDX_COMPLETION',len(files),'files',len(refs),'refs;8complete_native_benches,6exact_prior_paths,93tests;source rejected;goal incomplete',flush=True)

if __name__=='__main__':main()
