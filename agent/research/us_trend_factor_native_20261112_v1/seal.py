"""Seal native trend-adaptation failures without promoting incomplete inputs."""
from pathlib import Path
import ast,hashlib,sqlite3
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
    version=byhash.get(h);assert version,('Missing exact prior source',p,h)
    refs[version]=h;versions.append(dict(original_path=p,expected_sha256=h,exact_archive=version))
 p=read(HERE/'protocol.json');prep=read(HERE/'runtime/inputs_full_history/prepared.json');r=read(HERE/'results.json');out=HERE/'runtime/accounts_v1'
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 for mapping in [p['inputs'],prep['source_and_input_hashes'],prep['markets']['US']['input_hashes'],read(HERE/'implementation_freeze.json')['source_hashes'],read(out/'batch_manifest.json')['source_hashes'],read(HERE/'workflow_owners.json')['source_hashes']]:add(mapping)
 assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8 and not r['failed_accounts']
 assert len(r['matched_baseline_checks'])==2 and all(c['equity_positions_targets_exact_equal'] for c in r['matched_baseline_checks'])
 assert r['isolated_artifacts_disabled']==9 and r['selected_new_candidate'] is None and not any(a['meets_50_25'] for a in r['accounts']) and not any(g['passed'] for g in r['predictive_gates'])
 assert len(r['source_coverage_comparisons'])==2 and all(a['calendar_cagr_delta']<0 for a in r['source_coverage_comparisons'])
 with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8 and db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]==9
  assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
  for a in r['accounts']:
   run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success' and a['complete']
   assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
   assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=? AND bench_type=? AND run_dir=?',(a['artifact_id'],'initial',str(run))).fetchone()[0]==1
   q=read(run/'research_provenance.json')
   for name,key in [('config.json','config_sha256'),('code/signal_engine.py','signal_sha256'),('data_bridge.yaml','bridge_sha256')]:assert sha(run/name)==q[key]
   assert q['source_hashes']==read(out/'batch_manifest.json')['source_hashes']
 v=read(HERE/'independent_verification.json');assert v['all_match'] and v['independent_formation_cells']==441045 and v['training_price_return_cells']==39600 and v['OLS_months']==80 and v['OLS_slope_cells']==880 and v['smoothed_slope_cells']==891 and v['forecast_cells']==40095
 assert v['max_absolute_feature_error']<2e-12 and v['max_absolute_OLS_slope_error']<2e-8 and v['max_absolute_forecast_error']<1e-7
 assert sha(HERE/'independent_verification.json')==read(HERE/'native_admission.json')['independent_verification_sha256']
 screen=read(HERE/'screen_summary.json');verify=screen['input_verification'];assert screen['calls']==15 and all(d['status']=='ok' for d in screen['diagnostic_results'])
 assert verify['monthly_rows']==81 and verify['source_regression_months']==80 and verify['partial_MA1000_admitted_cells']==4275
 for key in ['all_current_forecasts_nonconstant','source_and_coverage_masks_exact','baseline_blend_finite_eligibility_exact','future_labels_features_and_eligibility_prefix_exact','truncated_source_history_prefix_exact','original_quote_and_previous_score_strings_preserved','all_budgets_unchanged','registry_target_independent']:assert verify[key],key
 assert min(verify['source_admitted_by_decision'].values())==453 and verify['max_funded_quote_overlap_relative_error']<1e-10
 assert '21 passed' in (HERE/'tests_initial.log').read_text()
 assert (HERE/'prepare_initial_source_type_failure.log').exists() and (HERE/'prepare_cropped_history_failure.log').exists()
 assert not (HERE/'runtime/inputs_recent/factor_receipts.json').exists()
 assert read(HERE/'warmup_admission.json')['before_any_new_predictive_results_or_accounts']
 correction=read(HERE/'validation_corrections.json');assert correction['no_financial_rerun_or_tuning'] and sha(HERE/'prepare.py')==correction['current_adapter_sha256'] and sha(HERE/'verify_arithmetic.py')==correction['independent_checker_sha256']
 alias=read(HERE/'score_alias_and_correlation_audit.json');assert alias['source_score_cells_exactly_checked']==83160 and len(alias['native_engine_checks'])==8 and all(e['field_matches_current_policy'] for e in alias['native_engine_checks']) and alias['no_retained_insider_blend_field_reused']
 assert not any(c['near_duplicate_cross_sections'] for c in alias['rank_correlations'])
 for row in read(HERE/'source_receipts.json')+[read(HERE/'asrol_source_receipt.json')]:assert row['status']==200 and sha(row['path'])==row['sha256'];refs[row['path']]=row['sha256']
 tree=ast.parse((HERE/'runtime/reference/TrendFactor.py.txt').read_text());lengths=[ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='lag_lengths' for t in n.targets)];assert lengths==[p['method']['horizons']]
 utility=(HERE/'runtime/reference/asrol.py.txt').read_text();assert 'window_size=window' in utility and 'min_samples: int = 1' in utility
 assert 'Version 2, June 1991' in (HERE/'runtime/reference/LICENSE.txt').read_text()
 for row in read(HERE/'source_version_archives.json'):assert sha(row['archive'])==row['old_sha256'];refs[row['archive']]=row['old_sha256']
 counters=Counter(x['tool'] for x in read(out/'tool_receipts.json'));assert sum(n for k,n in counters.items() if 'link' in k)==8
 assert read(out/'completion.json')['attempts']==read(out/'completion.json')['tool_success']==8 and not read(out/'completion.json')['source_drift']
 from src.factors.registry import Registry
 registry=Registry();core=registry.list(zoo='core');assert len(core)==73 and sum(registry.get(k).meta['stage']=='research' for k in core)==64 and registry.health()['failed']==0
 progress=HERE.parent/'multifactor_50_rd_20261111_v1/progress_trend_factor_20261112.json';assert read(progress)['milestones_sha256']==sha(HERE/'milestones.json');refs[str(progress)]=sha(progress)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_prior_source_versions=versions,research_batch_complete=True,broader_goal_complete=False,native_accounts=8,actual_initial_benches=8,exact_original_baseline_replicas=2,isolated_artifacts_disabled=9,native_factor_analysis_calls=15,tests_passed=21,independent_formation_states=441045,independent_training_labels=39600,independent_OLS_slope_cells=880,independent_forecast_states=40095,source_score_cells_exact=83160,core_registry_count=73,core_research_stage_count=64,source_predictive_rejection_retained=True,source_and_blend_failed_50_25=True,initial_partial_history_inputs_invalid_and_preserved=True,full_original_account_window_preserved=True,source_partial_MA1000_history_disclosed=True,CRSP_original_universe_and_totalreturn_replication=False,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0))
 print('SEALED_TREND_FORECAST',len(files),'files',len(refs),'refs;8native benches,15diagnostics,21tests;source andblend rejected;goal incomplete',flush=True)

if __name__=='__main__':main()
