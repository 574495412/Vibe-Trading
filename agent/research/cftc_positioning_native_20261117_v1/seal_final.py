"""Seal an actual failed native account study, retaining inputs and custody."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import shutil,sqlite3
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'evidence_manifest.json').exists()
 dependencies={}
 def check(files):
  for path,digest in files.items():
   assert sha(path)==digest,path
   if path in dependencies:assert dependencies[path]==digest,path
   dependencies[path]=digest
 p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')=='66bca63ed95da8fb895c93bbba571c3e88bd97de06ba8b4bcfe05cd29e581c1a'
 check(p['inputs']);check(read(HERE/'implementation_freeze.json')['files'])
 check(read(HERE/'account_admission.json')['files'])
 receipts=read(HERE/'source_receipts.json')+read(HERE/'download_receipts.json')
 assert len(receipts)==11 and sum(r['status']==200 for r in receipts)==10
 assert sum(r['status']==403 for r in receipts)==1
 for r in receipts:check({r['path']:r['sha256']})
 assert all(r['zip_signature']for r in read(HERE/'download_receipts.json'))
 assert '14 passed'in(HERE/'tests_v2.log').read_text()
 assert '4 failed, 10 passed'in(HERE/'tests.log').read_text()
 docs=read(HERE/'native_doc_readback.json');assert len(docs)==8
 assert all(r['result']['status']=='ok'and not r['result']['truncated']for r in docs)
 summary=read(HERE/'screen_summary.json');source=read(HERE/'independent_input_verification.json')
 assert summary['raw_weekly_observations']==243 and summary['special_publication_bounds']==24
 assert summary['known_states']==39 and summary['hot_states']==35 and summary['cool_states']==4 and summary['unknown_states']==3
 assert summary['prefix_state_row_comparisons']==206 and source['exact_integer_count_and_net_cells']==972
 assert source['monthly_states']==42 and source['native_functions_called']==0 and source['budget_cells_verified']==84
 check(source['source_dependencies']);check(source['original14financial_files_exact'])
 assert len(source['original14financial_files_exact'])==14
 batch=HERE/'runtime/accounts_v1';prepared=read(HERE/'runtime/inputs_recent/prepared.json')
 check(prepared['source_and_input_hashes'])
 completion=read(batch/'completion.json');assert completion['attempts']==completion['tool_success']==4 and not completion['source_drift']
 assert read(HERE/'native_process_result.json')['returncode']==0
 account=read(HERE/'results.json');assert account['native_attempts']==account['actual_successful_native_accounts']==account['actual_initial_bench_rows']==4
 assert not account['unknown_accounts']and not account['selected_new_candidate']and not account['target_historical_candidate_found']
 assert not account['goal_complete']and not any(a['meets_50_25']for a in account['accounts'])
 assert all(a['actual_sqlite_initial_bench']and a['all_cash_dividends_excluded']for a in account['accounts'])
 final=read(HERE/'final_verification.json');assert final['native_attempts']==final['complete_native_accounts']==final['actual_initial_benches']==4
 assert final['hypotheses_rejected']==final['isolated_artifacts_disabled']==4
 assert final['independent_native_NAV_rows']==3508 and final['actual_fill_fee_rows']==1069 and final['actual_native_target_cells_verified']==1764524
 check(final['financial_files_unchanged_by_lifecycle_update']);assert len(final['financial_files_unchanged_by_lifecycle_update'])==44
 check({final['snapshot']:final['snapshot_sha256']})
 with closing(sqlite3.connect((HERE/'strategy_store_before_rejection.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as old:
  with closing(sqlite3.connect((HERE/'strategy_store_snapshot.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as current:
   assert old.execute('SELECT *FROM bench_history ORDER BY id').fetchall()==current.execute('SELECT *FROM bench_history ORDER BY id').fetchall()
   assert current.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==4
   assert current.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==4
 tools=read(batch/'tool_receipts.json')
 for name in ['create_hypothesis','generate_backtest_config','scaffold_signal_engine','sdm_register','link_autopilot_backtest']:
  values=[r for r in tools if r['tool']==name];assert len(values)==4 and all(r['result']['status']=='ok'for r in values)
 rejected=read(HERE/'hypothesis_rejection_receipts.json')
 assert len(rejected)==8 and sum(r['tool']=='update_hypothesis'for r in rejected)==4
 assert all(r['result']['hypothesis']['status']=='rejected'for r in rejected if r['tool']=='update_hypothesis')
 for r in read(HERE/'prior_documentation_custody.json')['records']:check({r['exact_prior_archive']:r['sha256']})
 quote_links=read(batch/'storage_deduplication.json')['links'];assert len(quote_links)==2012
 for r in quote_links:
  check({r['canonical']:r['sha256'],r['file']:r['sha256']})
  left=Path(r['file']).stat();right=Path(r['canonical']).stat()
  assert (left.st_dev,left.st_ino)==(right.st_dev,right.st_ino)
 # Resolve legitimately extended shared documentation to the prior study's
 # own exact archives; never overwrite its frozen manifest or results.
 prior=HERE.parent/'mufg_calendar_consensus_native_20261117_v1'
 old_manifest=read(prior/'evidence_manifest.json');resolutions=[]
 for path,digest in old_manifest['files'].items():
  if sha(path)==digest:continue
  archive=prior/'owner_sources'/Path(path).relative_to(ROOT)
  assert archive.is_file()and sha(archive)==digest,path
  resolutions.append(dict(prior_live_owner=path,exact_prior_archive=str(archive),sha256=digest))
 save(HERE/'previous_mufg_evidence_custody.json',dict(original_manifest_sha256=sha(prior/'evidence_manifest.json'),
  previous_files_verified=len(old_manifest['files']),shared_documentation_archive_resolutions=resolutions,
  previous_experiment_inputs_and_results_unchanged=True))
 owners=[ROOT/name for name in ['agent/backtest/loaders/cftc_positioning.py','agent/backtest/loaders/cftc_positioning.md',
  'agent/tests/test_cftc_positioning.py','agent/src/tools/doc_reader_tool.py','agent/src/tools/hypothesis_tool.py',
  'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','pyproject.toml']]
 for path in owners:
  archive=HERE/'owner_sources'/path.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,archive)
  check({str(path):sha(path)})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status='closed_native_account_candidate_rejected',
  local_project_version='0.1.18',base_git_HEAD='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
  actual_native_accounts=4,actual_initial_benches=4,unknown_accounts=0,hypotheses_rejected=4,isolated_artifacts_disabled=4,
  code_tests_passed=14,source_DocReader_calls=8,weekly_source_observations=243,exact_count_net_fields_verified=972,
  special_publication_bindings=24,known_states=39,hot_states=35,cool_states=4,unknown_states=3,
  independently_checked_NAV_rows=3508,actual_fill_rows=1069,native_target_cells_checked=1764524,
  original14financial_files_exact=True,new_accepted_stock_alphas=0,core_inventory_unchanged=119,
  direct_HTTP_requests=11,new_CFTC_archive_requests=5,new_equity_quote_requests=0,new_SEC_requests=0,
  new_dividend_requests=0,new_corporate_action_requests=0,orders=0,services_changed=False,
  modeled_clocks_not_firstseen_certification=True,independent_OOS=False,production_eligible=False,goal_complete=False))
 files={str(path):sha(path)for path in HERE.rglob('*')if path.is_file()and '__pycache__'not in path.parts
  and path.name!='seal_final.log'and not path.name.endswith(('-wal','-shm'))}
 for path,digest in dependencies.items():
  if path in files:assert files[path]==digest,path
  files[path]=digest
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),
  actual_native_accounts=4,actual_initial_benches=4,unknown_accounts=0,original14financial_files_unchanged=True,goal_complete=False))
 for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
