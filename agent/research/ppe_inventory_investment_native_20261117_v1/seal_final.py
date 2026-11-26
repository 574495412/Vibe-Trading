"""Seal source-accounting predictive rejection and exact prior-study custody."""
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
import shutil,sqlite3
from common import HERE,ROOT,read,save,sha


def main():
 assert not(HERE/'evidence_manifest.json').exists()
 dependencies={}
 def check(files):
  for path,h in files.items():
   path=str(path);assert sha(path)==h,path
   if path in dependencies:assert dependencies[path]==h,path
   dependencies[path]=h
 freeze=read(HERE/'implementation_freeze.json');check(freeze['files']);check(freeze['inputs'])
 check(read(HERE/'sec_source_freeze.json'));check(read(HERE/'runtime/source_dependencies.json'));check(read(HERE/'runtime/peer_dependencies.json'))
 p=read(HERE/'protocol.json');screen=read(HERE/'screen_results.json');native=read(HERE/'input_verification.json');independent=read(HERE/'independent_input_verification.json');diagnostics=read(HERE/'independent_diagnostic_verification.json')
 assert native['issuers']==495 and native['snapshot_months']==54 and native['stock_month_states']==26730 and native['raw_finite_cells']==8442 and native['native_Registry_calls']==7
 assert native['actual_future_probe_issuers']==495 and native['issuers_with_actual_future_rows']==488 and native['actual_future_fact_rows_changed']==14840
 assert independent['selected_annual_snapshots_checked']==26730 and independent['point_field_states_checked']==80190 and independent['known_point_field_cells']==58724 and independent['exact_calendar_lag_cells']==124740
 assert independent['finite_factor_cells_checked']==8442 and independent['maximum_Decimal_factor_error']==0 and independent['new_native_input_or_factor_functions_called']==0
 assert screen['actual_factor_analysis_calls']==6 and screen['input_coverage_gate']and not screen['predictive_gate']and not screen['duplicate']and not screen['conditional_account_admission']
 assert not screen['new_accounts']and not screen['new_benches']and screen['calendar_cagr']is None
 assert len(read(HERE/'runtime/factor_receipts.json'))==6
 assert diagnostics['independent_scipy_IC_rows']==168 and diagnostics['diagnostic_group_index_cells']==840 and diagnostics['actual_benches']==0 and diagnostics['isolated_factor_disabled']==1
 assert '49 passed, 135 warnings'in(HERE/'tests_v2.log').read_text()and '7 failed, 42 passed'in(HERE/'tests.log').read_text()
 docs=read(HERE/'native_doc_readback.json');assert len(docs)==5 and all(x['status']=='ok'and not x['truncated']for x in docs)
 captured=read(HERE/'source_receipts.json');http=[x for x in captured if 'url'in x];assert len(http)==2 and all(x['status']==200 and x['git_blob_sha']==x['expected_git_blob_sha']for x in http)
 check({x['path']:x['sha256']for x in captured})
 snapshot=Path(diagnostics['snapshot']);check({str(snapshot):diagnostics['snapshot_sha256']})
 with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
  assert db.execute('select count(*)from artifacts').fetchone()[0]==1
  assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==1
  assert db.execute('select count(*)from bench_history').fetchone()[0]==0
 original=read(p['inputs']['baseline_readback']['path'])['original14financial_files_exact'];assert len(original)==14;check(original)
 oldtest=HERE/'references/prior_core119_test.py.txt';prior_digest=read(HERE/'execution_prestate.json')['prior_core_test_sha256'];check({str(oldtest):prior_digest})
 volume=HERE.parent/'alpha101_volume_range_native_20261117_v1/evidence_manifest.json'
 assert read(volume)['files'][str(ROOT/'agent/tests/factors/test_core_registry.py')]==prior_digest
 save(HERE/'prior_registry_test_custody.json',dict(prior_live_owner=str(ROOT/'agent/tests/factors/test_core_registry.py'),prior_sha256=prior_digest,exact_prior_source_copy=str(oldtest),prior_manifest=str(volume),prior_manifest_sha256=sha(volume),inventory_extension_not_old_test_failure=True))
 # The immediately prior seal remains intact; later shared documentation is
 # resolved to its exact archived bytes,not overwritten to make hashes pass.
 prior=HERE.parent/'alpha101_interactions_native_20261117_v1';old=read(prior/'evidence_manifest.json');changes=[]
 for path,h in old['files'].items():
  if sha(path)==h:continue
  rel=Path(path).relative_to(ROOT);candidates=[prior/'closure_owner_sources'/rel,prior/'owner_sources'/rel,HERE/'prior_documentation'/rel]
  archive=next((x for x in candidates if x.is_file()and sha(x)==h),None);assert archive is not None,path
  check({str(archive):h});changes.append(dict(live_owner=path,exact_prior_archive=str(archive),sha256=h))
 save(HERE/'previous_evidence_custody.json',dict(prior_manifest_sha256=sha(prior/'evidence_manifest.json'),files_verified=len(old['files']),shared_owner_archive_resolutions=changes,previous_inputs_and_results_unchanged=True))
 dedup=read(HERE/'runtime/deduplication.json');assert len(dedup['compared'])==217 and len(dedup['skipped'])==13
 result=dict(at=datetime.now(timezone.utc).isoformat(),status='native_monthly_investment_predictive_rejected',factor_id=p['factor_id'],actual_native_FA_calls=6,native_Registry_calls=7,new_research_definitions=1,new_accepted_stock_alphas=0,core_inventory=dict(total=120,upstream=3,research=111,validated_crypto=6),summaries=screen['summaries'],input_verification=native,independent_input_verification=independent,diagnostic_verification=diagnostics,largest_cached_peer_absPearson=dedup['compared'][0]['mean_abs_pearson'],source_original_3x3_portfolio_replicated=False,new_native_accounts=0,new_actual_benches=0,isolated_factor_disabled=1,calendar_cagr=None,max_drawdown=None,original14financial_files_exact=original,independent_OOS=False,goal_complete=False,new_source_HTTP=2,web_source_lookups=3,new_market_SEC_news_dividend_action_requests=0,orders=0,services_changed=False)
 save(HERE/'results.json',result)
 owners=[ROOT/x for x in ['agent/backtest/loaders/annual_investment_inputs.py','agent/backtest/loaders/annual_investment_inputs.md','agent/src/factors/zoo/core/neg_ppe_inventory_investment_1y.py','agent/src/factors/zoo/core/neg_ppe_inventory_investment_1y.md','agent/tests/test_annual_investment_inputs.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','pyproject.toml']]
 for path in owners:
  target=HERE/'closure_owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target);check({str(path):sha(path)})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status=result['status'],local_version=p['project_version'],HEAD=p['head'],actual_native_FA_calls=6,native_Registry_calls=7,code_tests_passed=49,source_DocReader_calls=5,original_source_HTTP=2,point_snapshots=26730,point_states=80190,lag_cells=124740,finite_factor_cells=8442,independent_IC_rows=168,independent_group_cells=840,new_research_definitions=1,new_accepted_stock_alphas=0,actual_accounts=0,actual_benches=0,original14financial_files_exact=True,orders=0,services_changed=False,goal_complete=False))
 files={str(x):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='seal_final.log'and not x.name.endswith(('-wal','-shm'))}
 for path,h in dependencies.items():
  if path in files:assert files[path]==h,path
  files[path]=h
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),actual_native_FA_calls=6,actual_native_accounts=0,actual_benches=0,original14financial_files_unchanged=True,goal_complete=False))
 for path,h in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==h,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
