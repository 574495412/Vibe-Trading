"""Seal source-characteristic failure with actual native account/bench evidence."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
 assert not (HERE/'evidence_manifest.json').exists();cache={}
 def sha(path):
  p=Path(path);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['seal.log','evidence_manifest.json']}
 archives={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for p,h in mapping.items():
   if Path(p).exists() and sha(p)==h:refs[p]=h
   else:
    archived=archives.get(h);assert archived,('Missing exact source version',p,h);refs[archived]=h;versions.append(dict(original_path=p,expected_sha256=h,archive=archived))
 protocol=read(HERE/'protocol.json');result=read(HERE/'results.json');out=HERE/'runtime/accounts_v1';prep=read(HERE/'runtime/inputs_recent/prepared.json')
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes']);add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes']);add(read(out/'batch_manifest.json')['source_hashes'])
 assert result['native_attempts']==result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==8 and not result['failed_accounts']
 assert len(result['matched_baseline_checks'])==2 and result['isolated_artifacts_disabled']==9 and result['selected_new_candidate'] is None
 assert not any(a['meets_50_25'] for a in result['accounts']) and not any(a['passed'] for a in result['predictive_gates'])
 assert len(result['source_coverage_comparisons'])==2 and all(a['calendar_cagr_delta']<0 for a in result['source_coverage_comparisons'])
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
 assert '17 passed' in (HERE/'tests.log').read_text()
 assert (HERE/'tests_initial_missing_contract_failure.log').exists()
 screen=read(HERE/'screen_summary.json');verify=screen['input_verification'];assert screen['calls']==15 and all(r['status']=='ok' for r in screen['diagnostic_results'])
 assert verify['scalar_formula_cells_checked']==25854 and verify['EPS_snapshot_clocks_and_quarters_checked']==36251 and verify['eligibility_baseline_blend_exact'] and verify['source_coverage_control_masks_exact'] and verify['future_input_perturbation_exact_prefix'] and verify['truncated_history_exact_prefix'] and verify['all_original_quote_strings_preserved']
 assert min(verify['admitted_by_decision'].values())==190 and max(verify['admitted_by_decision'].values())==424
 for row in read(HERE/'source_reference.json')['files']:assert sha(row['path'])==row['sha256'];refs[row['path']]=row['sha256']
 for row in read(HERE/'source_version_archives.json'):assert sha(row['archive'])==row['old_sha256']
 metadata=read(HERE/'metadata_label_correction.json');assert metadata['no_financial_rerun_or_rule_change'];add(metadata['financial_artifact_hashes_unchanged'])
 assert not read(out/'completion.json')['source_drift']
 for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/factors/zoo/core/sec_drift_eps_surprise.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_prior_source_versions=versions,checkpoint_complete=True,broader_goal_complete=False,actual_native_accounts=8,actual_initial_bench_rows=8,isolated_artifacts_disabled=9,native_factor_analysis_calls=15,targeted_tests_passed=17,independent_scalar_formula_cells=25854,EPS_snapshot_clock_checks=36251,exact_original_baseline_replicas=2,source_coverage_masks_exact=True,blend_baseline_eligibility_exact=True,core_registry_count=71,core_research_stage_count=62,raw_predictive_gates_failed=True,all_new_candidates_failed_50_25=True,old_QC_SUE_rejection_preserved=True,source_monthly_skip_missing_not_eight_announcements=True,original_Compustat_CRSP_replication=False,historical_first_seen_uncertified=True,independent_oos=False,production_eligible=False,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,orders_submitted=0,services_changed=0))
 print('SEALED_EPS_DRIFT',len(files),'files',len(refs),'refs;8native benches,15diagnostics,17tests;source/blend rejected;goal incomplete',flush=True)
if __name__=='__main__':main()
