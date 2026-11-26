"""Close the native input rejection and exact-source custody, not returns."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from freeze_and_capture import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'evidence_manifest.json').exists()
 dependencies={}
 def check(files):
  for path,digest in files.items():
   assert sha(path)==digest,path
   if path in dependencies:assert dependencies[path]==digest,path
   dependencies[path]=digest
 for name in ['implementation_freeze.json','implementation_freeze_v2.json']:
  check(read(HERE/name)['files'])
 check(read(HERE/'prior_owner_custody.json')['files'])
 p=read(HERE/'protocol.json');check(p['inputs'])
 assert sha(HERE/'protocol.json')=='3d39fc438f7c369ca4f6a011720ecda5d33d40cfd8a4aa63fbfa01ab5ffe843e'
 freeze=read(HERE/'capture_freeze.json')
 assert sha(HERE/'freeze_and_capture.py')==freeze['script_sha256']
 freeze2=read(HERE/'capture_api_v2_freeze.json')
 assert sha(HERE/'capture_api_v2.py')==freeze2['script_sha256']
 assert sha(HERE/'source_discovery_addendum_v2.json')==freeze2['addendum_sha256']
 assert sha(HERE/'protocol.json')==freeze['protocol_sha256']==freeze2['protocol_sha256']
 first=read(HERE/'document_capture.json');capture=read(HERE/'document_capture_v2.json')
 assert first['complete']and first['captures']==[]and len(first['missing'])==42
 assert capture['complete']and len(capture['captures'])==29 and len(capture['missing'])==13
 assert all(x['receipt']['status']==200 for x in capture['captures'])
 receipts=read(HERE/'probe_receipts.json')
 for name in ['catalog_probe_receipt.json','pagination_probe_receipt.json','public_search_script_receipt.json']:
  receipts.append(read(HERE/name))
 receipts+=read(HERE/'capture_progress.json')['receipts']+read(HERE/'capture_progress_v2.json')['receipts']
 assert len(receipts)==74
 for r in receipts:
  assert r.get('status')==200 and r.get('complete',True),r
  check({r['path']:r['sha256']})
 api=read(HERE/'catalog_selection_v2.json')
 assert api['catalog_pages']==20 and len(api['entries'])==114
 result=read(HERE/'results.json');assert result==read(HERE/'input_results.json')
 assert result['known_decisions']==7 and result['hot']==0 and result['cool']==7 and result['unknown_decisions']==35
 assert not result['input_gate_passed']and result['source_forecasts']==7
 assert result['new_native_accounts']==result['new_actual_benches']==result['native_FA_calls']==result['new_Registry_definitions']==0
 assert result['calendar_cagr']is None and result['max_drawdown']is None
 assert not list(HERE.rglob('strategy_store*.db'))
 assert result['actual_monthly_native_calls']==9 and result['internal_pairing_calls_from9monthly']==234
 assert result['prefix_state_row_comparisons']==192
 verification=read(HERE/'independent_verification.json')
 assert verification['source_forecast_and_BLS_rows']==7 and verification['independent_unknown_source_reasons']==22
 assert verification['independent_decisions']==42 and verification['native_functions_called']==0
 check(verification['source_dependencies']);check(verification['original14financial_files_exact'])
 assert len(verification['original14financial_files_exact'])==14
 compat=read(HERE/'runtime_v2/original_default_compatibility.json')
 assert compat['forecast_rows']==54 and compat['decision_rows']==42 and compat['old_actual_default_admission_and_states_exact']
 check({str(HERE.parent/'factset_cpi_window_native_20261116_v2/runtime_v4/forecast_contract.csv'):compat['forecast_source_sha256']})
 assert '72 passed'in(HERE/'tests_v2.log').read_text()
 doc=read(HERE/'native_doc_readback.json')
 assert len(doc)==29 and all(r['result']['status']=='ok'and not r['result']['truncated']for r in doc)
 assert 'outside allowed document roots'in(HERE/'prepare_native.log').read_text()
 assert 'SyntaxError'in(HERE/'tests.log').read_text()
 for r in read(HERE/'documentation_owner_custody.json')['records']:
  check({r['exact_archive']:r['sha256']})
 # Previously sealed Alpha101 evidence keeps its exact source archives even
 # when later research legitimately extends the shared skill documentation.
 previous=HERE.parent/'alpha101_volume_range_native_20261117_v1'
 previous_manifest=read(previous/'evidence_manifest.json');resolutions=[]
 for path,digest in previous_manifest['files'].items():
  if sha(path)==digest:continue
  source=Path(path);archive=previous/'owner_sources'/source.relative_to(ROOT)
  assert archive.is_file()and sha(archive)==digest,path
  resolutions.append(dict(original_live_owner=path,exact_prior_archive=str(archive),sha256=digest))
 save(HERE/'previous_alpha101_evidence_custody.json',dict(original_manifest_sha256=sha(previous/'evidence_manifest.json'),
  original_files_verified=len(previous_manifest['files']),later_shared_owner_archive_resolutions=resolutions,
  prior_frozen_experiment_and_results_unchanged=True))
 save(HERE/'clock_comparability_audit.json',dict(native_clock='actual XNYSclose',
  prior_formation_clock='actual XNYSclose+5minutes',decisions_verified=42,
  timestamps_equal=False,source_information_sets_equal=verification['original_closeplus5_same_information_sets']))
 owners=[ROOT/p for p in ['agent/backtest/loaders/mufg_weekly_cpi.py','agent/backtest/loaders/mufg_weekly_cpi.md',
  'agent/backtest/loaders/macro_surprises.py','agent/backtest/loaders/macro_surprises.md','agent/tests/test_mufg_weekly_cpi.py',
  'agent/tests/test_macro_surprises.py','agent/tests/test_factset_cpi_preview.py',
  'agent/src/tools/doc_reader_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
 for source in owners:
  target=HERE/'owner_sources'/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(source,target);check({str(source):sha(source)})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status='closed_native_input_support_rejection',
  actual_successful_native_DocReader_calls=29,prior_DocReader_root_error_calls=1,actual_native_source_parser_calls=29,
  actual_new_monthly_calls=9,old_new_compatibility_monthly_calls=2,source_forecasts=7,known_decisions=7,
  unknown_decisions=35,hot=0,cool=7,tests_passed=72,actual_HTTP_receipts=74,core_inventory_unchanged=119,
  input_support_passed=False,new_accepted_stock_alphas=0,new_accounts=0,new_actual_benches=0,
  calendar_cagr=None,max_drawdown=None,new_market_SEC_dividend_action_requests=0,
  original14financial_files_exact=True,original_FactSet_default_replay_exact=True,
  independent_OOS=False,production_eligible=False,goal_complete=False,orders=0,services_changed=False))
 files={str(path):sha(path)for path in HERE.rglob('*')if path.is_file()and '__pycache__'not in path.parts
  and path.name!='seal_final.log'and not path.name.endswith(('-wal','-shm'))}
 for path,digest in dependencies.items():
  if path in files:assert files[path]==digest,path
  files[path]=digest
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),
  actual_native_source_parser_calls=29,source_forecasts=7,new_accounts=0,actual_benches=0,
  original14financial_files_unchanged=True,goal_complete=False))
 for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
