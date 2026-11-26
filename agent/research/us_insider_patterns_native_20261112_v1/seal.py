"""Seal completed native evidence plus explicit failed/UNKNOWN source accounts."""
from pathlib import Path
import hashlib,sqlite3
from collections import Counter
from common import HERE,ROOT,read,save

def main():
 assert not (HERE/'evidence_manifest.json').exists();cache={}
 def sha(path):
  path=Path(path);s=path.stat();key=s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns
  if key not in cache:cache[key]=hashlib.sha256(path.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['seal.log','evidence_manifest.json']}
 byhash={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for p,h in mapping.items():
   if Path(p).exists() and sha(p)==h:refs[p]=h
   else:
    archive=byhash.get(h);assert archive,('Missing exact prior source',p,h);refs[archive]=h;versions.append(dict(original_path=p,expected_sha256=h,archive=archive))
 protocol=read(HERE/'protocol.json');result=read(HERE/'results.json');out=HERE/'runtime/accounts_v1';prep=read(HERE/'runtime/inputs_checked/prepared.json');oldprep=read(HERE/'runtime/inputs_recent/prepared.json')
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 for mapping in [protocol['inputs'],read(HERE/'input_protocol.json')['dependencies'],read(HERE/'pattern_audit_plan.json')['dependencies'],read(HERE/'implementation_freeze.json')['source_hashes'],prep['source_and_input_hashes'],oldprep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],oldprep['markets']['US']['input_hashes'],read(out/'batch_manifest.json')['source_hashes']]:add(mapping)
 verified=read(HERE/'independent_pattern_verification.json');assert verified['all_match'] and verified['raw_archives_checked']==31 and verified['raw_source_rows_checked']==5659925 and verified['raw_original_coded_PS_rows_checked']==903473 and verified['raw_amendment_metadata_checked']==25586 and verified['annual_actor_states_checked']==258076 and verified['issuer_count_cells_checked']==20916 and verified['filing_windows_checked']==42
 assert result['native_attempts']==8 and result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==6 and len(result['failed_accounts'])==2
 assert len(result['matched_baseline_checks'])==2 and all(r['equity_positions_targets_exact_equal'] for r in result['matched_baseline_checks'])
 assert result['isolated_artifacts_disabled']==9 and result['selected_new_candidate'] is None and not result['goal_complete']
 assert not any(a['meets_50_25'] for a in result['accounts']) and not any(g['passed'] for g in result['predictive_gates'])
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==6 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
  for a in result['accounts']:
   run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success' and a['complete']
   assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=? AND bench_type=? AND run_dir=?',(a['artifact_id'],'initial',str(run))).fetchone()[0]==1
   assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
  for a in result['failed_accounts']:
   run=Path(a['run_dir']);assert a['policy']=='pattern_source' and a['full_window_returns'] is None and a['economic_outcome']=='UNKNOWN_NATIVE_MATERIAL_ACTION'
   assert read(run/'state.json')['status']=='failed' and read(run/'bench_readback.json')==[]
   assert not (run/'artifacts/equity.csv').exists() and db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchone()[0]==0
 counts=Counter(r['tool'] for r in read(out/'tool_receipts.json'))
 # Inspect the actual names returned by the owning tool, not an assumed alias.
 assert sum(n for k,n in counts.items() if 'link' in k)==6,counts
 assert not read(out/'completion.json')['source_drift'] and read(out/'completion.json')['attempts']==8
 screen=read(HERE/'screen_summary.json');initial=read(HERE/'runtime/source_versions/screen_summary_initial_close_context.json')
 assert screen['calls']==initial['calls']==15
 assert all(r['status']=='ok' for r in screen['diagnostic_results']+initial['diagnostic_results'])
 for a,b in zip(screen['diagnostic_results'],initial['diagnostic_results'],strict=True):
  assert a['split']==b['split'] and a['factor']==b['factor']
  for k in ['ic_mean','ir','ic_positive_ratio']:assert a[k]==b[k]
 verify=screen['input_verification'];assert verify['scalar_formula_cells_checked']==32438 and verify['source_and_control_masks_exact'] and verify['baseline_blend_eligibility_exact'] and verify['source_history_prefix_invariance_actual_dates'] and verify['Registry_future_mutation_and_truncation_exact'] and verify['all_original_quote_strings_preserved'] and verify['all_budgets_unchanged']
 assert '35 passed' in (HERE/'tests_registry.log').read_text() and '3 failed, 10 passed' in (HERE/'tests_patterns_initial.log').read_text()
 eq=read(HERE/'input_context_equivalence.json');assert eq['all_four_score_panels_byte_exact'] and not eq['correction_changed_financial_signal_values']
 for row in eq['identical_files_hardlinked']:assert sha(row['path'])==sha(row['canonical'])==row['sha256']
 plan=read(HERE/'evaluation_actual_plan.json');assert sha(HERE/'evaluate_actual.py')==plan['source_sha256'] and sha(out/'completion.json')==plan['financial_batch_completion_sha256']
 gap=read(HERE/'native_gap_bdx.json');assert len(gap['affected_runs'])==2 and gap['status']=='REQUIRED_NATIVE_INTEGRATION_NOT_IMPLEMENTED_OR_ADMITTED'
 for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/backtest/loaders/sec_insider_patterns.py',ROOT/'agent/src/factors/zoo/core/sec_insider_buyer_count.py',ROOT/'agent/tests/test_sec_insider_patterns.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',HERE.parent/'multifactor_50_rd_20261111_v1/progress_insider_patterns_20261112.json']:refs[str(p)]=sha(p)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_prior_source_versions=versions,research_batch_terminal=True,broader_goal_complete=False,full_source_strategy_account_lifecycle_success=False,actual_native_attempts=8,actual_completed_native_accounts=6,actual_initial_benches=6,unknown_native_accounts=2,isolated_artifacts_disabled=9,canonical_native_factor_diagnostics=15,total_factor_analysis_calls_executed=30,unique_factor_diagnostic_sets=15,tests_passed=35,independent_raw_source_rows=5659925,independent_annual_states=258076,independent_issuer_windows=20916,exact_original_baseline_replicas=2,core_registry_count=72,core_research_stage_count=63,predictive_rejection_preserved=True,completed_candidate_economic_rejection=True,source_economic_outcome='UNKNOWN_NATIVE_MATERIAL_ACTION_BDX',no_partial_or_external_returns=True,input_context_correction_before_accounts_and_exact_signals=True,original_paper_replication=False,historical_first_seen_certified=False,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0))
 print('SEALED_INSIDE_PATTERNS',len(files),'files',len(refs),'refs;6complete_native_benches,2UNKNOWN;goal incomplete',flush=True)

if __name__=='__main__':main()
