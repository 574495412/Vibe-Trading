"""Seal completed native follow-up and exact retained parent versions."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
 assert not (HERE/'evidence_manifest.json').exists();cache={}
 def sha(p):
  p=Path(p);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['evidence_manifest.json','seal.log']}
 archives={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for p,h in mapping.items():
   if Path(p).exists() and sha(p)==h:refs[p]=h
   else:
    archive=archives.get(h);assert archive,('Missing exact source version',p,h)
    refs[archive]=h;versions.append(dict(original_path=p,expected_sha256=h,archive=archive))
 protocol=read(HERE/'protocol.json');result=read(HERE/'results.json');out=HERE/'runtime/accounts_v1';prep=read(HERE/'runtime/inputs_recent/prepared.json')
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes']);add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes']);add(read(out/'batch_manifest.json')['source_hashes'])
 parent=HERE.parent/'clenow_portfolio_native_20261112_v1';old=read(parent/'evidence_manifest.json')
 # Parent files remain byte-exact;changed shared owners are preserved in the
 # explicit before-extension archive rather than silently changing old proof.
 add(old['files']);add(old['dependencies'])
 assert result['native_attempts']==result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==8
 assert not result['failed_accounts'] and len(result['matched_baseline_checks'])==4 and result['isolated_artifacts_disabled']==9
 assert len(result['pxd_entitlement_checks'])==4 and result['selected_new_candidate'] is None
 assert not any(a['meets_50_25'] for a in result['accounts']) and not any(p['passed'] for p in result['predictive_gates'])
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
 assert '52 passed' in (HERE/'tests.log').read_text()
 verify=read(HERE/'input_admission_verification.json');assert verify['single_config_event_changed'] and verify['all_other_config_fields_exact'] and verify['quote_files_exactly_equal']==503 and verify['score_features_budgets_calendars_unchanged'] and verify['sec_index_and_UTC_submissions_clock_agree']
 for link in verify['links']:assert sha(link['path'])==sha(link['source'])==link['sha256']
 for a in read(HERE/'source_version_archives.json'):assert sha(a['archive'])==a['old_sha256']
 for row in read(HERE/'source_receipts.json'):
  if row.get('status') is not None:assert sha(row['path'])==row['sha256']
 assert read(HERE/'terms_receipt.json')['status']==200
 event=read(HERE/'admitted_event.json');assert event['ratio']==2.3234 and event['completion_available_at']=='2024-05-03T13:04:23+00:00'
 assert event['completion_clock_sha256']==sha(HERE/'runtime/reference/sec_index.html')
 costs=read(HERE/'cost_burden.json');assert len(costs['records'])==8 and costs['no_alternative_account_computed']
 assert read(out/'completion.json')['source_drift'] is False
 for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_prior_version_archives=versions,checkpoint_complete=True,broader_goal_complete=False,actual_native_accounts=8,actual_initial_bench_rows=8,completed_source_accounts=4,exact_original_controls=4,isolated_artifacts_disabled=9,targeted_tests_passed=52,new_factor_analysis_calls=0,reused_native_diagnostic_calls=3,all_source_policies_failed_50_25=True,source_portfolio_economic_verdict='REJECT_50_25',old_unknown_and_failure_records_preserved=True,single_material_event_admitted='PXD2024-05-03',other_configuration_and_quote_inputs_unchanged=True,new_native_exact_SEC_clock_opt_in=True,legacy_default_clock_preserved=True,fractional_cash_not_spendable=True,historical_first_seen_and_custody_uncertified=True,new_market_requests=0,new_dividend_requests=0,orders_submitted=0,services_changed=0,independent_oos=False,production_eligible=False))
 print('SEALED_PXD_FOLLOWUP',len(files),'files',len(refs),'refs;8native accounts/benches,4exact controls;source strategies rejected;goal incomplete',flush=True)
if __name__=='__main__':main()
