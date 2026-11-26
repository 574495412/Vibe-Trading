"""Seal actual completed native accounts, original failures and shared-source custody."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import os,shutil,sqlite3
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'evidence_manifest.json').exists()
 dependencies={}
 def check(files):
  for path,digest in files.items():
   path=str(path);assert sha(path)==digest,path
   if path in dependencies:assert dependencies[path]==digest,path
   dependencies[path]=digest
 frozen=read(HERE/'implementation_freeze.json')
 for group in ['owner_hashes','input_hashes']:check(frozen[group])
 assert '199 passed'in(HERE/'tests_v5.log').read_text()
 assert '1 failed, 89 passed'in(HERE/'tests_v2.log').read_text()
 assert 'SyntaxError'in(HERE/'tests.log').read_text()
 assert read(HERE/'native_process_result.json')['returncode']==0
 r=read(HERE/'results.json');v=read(HERE/'final_verification.json');batch=HERE/'runtime/accounts_v1'
 assert read(batch/'completion.json')['attempts']==read(batch/'completion.json')['tool_success']==6
 assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==6
 assert not r['unknown_accounts']and not r['selected_new_candidate']and not r['target_historical_candidate_found']
 assert len(r['matched_baseline_checks'])==4 and all(a['original503_financial_path_exact']for a in r['matched_baseline_checks'])
 assert v['complete_native_accounts']==v['actual_initial_benches']==v['hypotheses_rejected']==v['isolated_artifacts_disabled']==6
 assert v['independent_native_NAV_rows']==5262 and v['actual_fill_rows']==2100 and v['native_target_cells_checked']==1766278
 check(v['financial_files_unchanged_by_lifecycle_update']);assert len(v['financial_files_unchanged_by_lifecycle_update'])==72
 check(read(HERE/'protocol.json')['original14financial_files_exact'])
 policy=read(HERE/'native_day_policy_audit.json');assert len(policy)==2
 assert sum(a['source_order_requests_checked']for a in policy)==3891
 assert [a['sourced_close_successors_checked'][0]['quantity']for a in policy]==[93,88]
 with closing(sqlite3.connect((HERE/'strategy_store_before_rejection.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as old:
  with closing(sqlite3.connect((HERE/'strategy_store_snapshot.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True))as current:
   assert old.execute('select *from bench_history order by id').fetchall()==current.execute('select *from bench_history order by id').fetchall()
   assert current.execute('select count(*)from bench_history').fetchone()[0]==6
   assert current.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==6
 receipts=read(batch/'tool_receipts.json')
 for tool in ['create_hypothesis','generate_backtest_config','scaffold_signal_engine','sdm_register','link_autopilot_backtest']:
  values=[x for x in receipts if x['tool']==tool];assert len(values)==6 and all(x['result']['status']=='ok'for x in values)
 rejections=read(HERE/'hypothesis_rejection_receipts.json');assert len(rejections)==12
 assert all(x['result']['hypothesis']['status']=='rejected'for x in rejections if x['tool']=='update_hypothesis')
 # First account creates the MRL-extra quote canonical; later accounts link
 # only byte-identical, already closed writer outputs.
 links=read(batch/'storage_deduplication.json')['links'];assert len(links)>=5*503
 for x in links:
  check({x['file']:x['sha256'],x['canonical']:x['sha256']})
  a=Path(x['file']).stat();b=Path(x['canonical']).stat();assert(a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
 # Legitimate later shared-owner edits must resolve to exact historical sources,
 # never mutate the prior manifest or relabel its old result.
 prior=HERE.parent/'cftc_positioning_native_20261117_v1'
 manifest=read(prior/'evidence_manifest.json');resolutions=[]
 for path,digest in manifest['files'].items():
  if sha(path)==digest:continue
  relative=Path(path).relative_to(ROOT)
  choices=[prior/'owner_sources'/relative,prior/'runtime/accounts_v1/owner_sources'/relative,HERE/'prior_owner_sources'/relative]
  archive=next((p for p in choices if p.is_file()and sha(p)==digest),None)
  assert archive is not None,path
  check({str(archive):digest});resolutions.append(dict(live_owner=path,exact_prior_archive=str(archive),sha256=digest))
 save(HERE/'previous_cftc_evidence_custody.json',dict(previous_manifest_sha256=sha(prior/'evidence_manifest.json'),previous_files_verified=len(manifest['files']),shared_owner_archive_resolutions=resolutions,previous_inputs_and_financial_results_unchanged=True))
 old_study=HERE.parent/'bensdorp_mrl_native_20261113_v1';old_manifest=read(old_study/'evidence_manifest.json')
 for path,digest in old_manifest['files'].items():assert sha(old_study/path)==digest,path
 prior_accounts=read(old_study/'runtime/accounts_v1/accounts.json');unknown=[a for a in prior_accounts if a['status']!='ok']
 assert len(unknown)==2 and all(a['bench_rows']==0 for a in unknown)
 save(HERE/'prior_MRL_custody.json',dict(old_manifest_sha256=sha(old_study/'evidence_manifest.json'),unchanged_files=len(old_manifest['files']),old_UNKNOWN_run_dirs=[a['run_dir']for a in unknown],old_failures_not_retroactively_completed=True))
 owners=[ROOT/n for n in ['agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/cash_day_orders.md','agent/tests/test_cash_day_successor.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','pyproject.toml']]
 for path in owners:
  archive=HERE/'owner_sources'/path.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,archive);check({str(path):sha(path)})
 macro=HERE.parent/'macro_news_participation_native_20261117_v8';macro_manifest=read(macro/'evidence_manifest.json')
 for path,digest in macro_manifest['files'].items():assert sha(path)==digest,path
 check({str(macro/'evidence_manifest.json'):sha(macro/'evidence_manifest.json')})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status='closed_native_execution_completion_candidate_rejected',local_version='0.1.18',HEAD='915f2713e2d5476a26663c69f32c5a9a1d4bea64',actual_attempts=6,complete_accounts=6,actual_initial_benches=6,unknown_accounts=0,old_UNKNOWN_preserved=2,code_tests_passed=199,native_NAV_rows=5262,native_fills=2100,native_target_cells_checked=1766278,source_order_requests_checked=3891,new_network_requests=0,new_Registry=0,new_FA=0,original14financial_files_exact=True,goal_complete=False,orders=0,services_changed=False,independent_OOS=False,production_eligible=False))
 files={str(p):sha(p)for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and p.name!='seal_final.log'and not p.name.endswith(('-wal','-shm'))}
 for path,digest in dependencies.items():
  if path in files:assert files[path]==digest,path
  files[path]=digest
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),actual_native_accounts=6,actual_initial_benches=6,unknown_accounts=0,original14financial_files_unchanged=True,goal_complete=False))
 for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
