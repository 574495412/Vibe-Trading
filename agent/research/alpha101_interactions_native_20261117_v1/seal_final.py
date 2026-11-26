"""Seal the rejected six-signal batch and exact prior-owner custody."""
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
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
 frozen=read(HERE/'implementation_freeze.json');check(frozen['files']);check(frozen['input_hashes'])
 p=read(HERE/'protocol.json');r=read(HERE/'results.json');screen=read(HERE/'screen_results.json')
 assert r['native_FA_calls']==72 and r['primary_native_Registry_calls']==1242 and r['causal_recompute_Registry_calls']==36 and r['compatibility_Registry_calls']==60
 assert r['native_accounts']==r['actual_SQLite_benches']==r['new_Registry_definitions']==0 and r['funded_CAGR']is None and r['funded_max_drawdown']is None
 assert r['isolated_factors_disabled']==6 and r['conditional_accounts_unstarted']
 assert all(not v['predictive_gate']and not v['conditional_account_admission']for v in screen['states'].values())
 assert screen['actual_Registry_errors']==0
 assert sum(v['duplicate']for v in screen['states'].values())==1 and screen['states']['alpha101_101']['duplicate']
 assert '65 passed'in(HERE/'tests.log').read_text()and 'AssertionError'in(HERE/'finalize_failure_v1.log').read_text()
 receipts=read(HERE/'runtime/factor_receipts.json');assert len(receipts)==72 and all(x['result']['status']=='ok'for x in receipts)
 docs=read(HERE/'native_doc_readback.json');assert len(docs)==6 and all(x['result']['status']=='ok'and not x['result']['truncated']for x in docs)
 reuse=read(HERE/'source_reuse.json');assert not reuse['notebook_executed']and not reuse['new_direct_source_HTTP']
 check({reuse['paper_path']:reuse['paper_sha256'],reuse['github_source']['path']:reuse['github_source']['sha256']})
 score=read(HERE/'independent_score_verification.json');assert score['source_support_cells']==614790 and score['finite_score_cells']==601057 and all(v==0 for v in score['maximum_score_errors'].values())
 assert score['original_OHLC_cells_exact']==3356100 and score['original_volume_cells_exact']==839025
 assert score['native021_vs_literal_branch_changes']==0 and score['native101_vs_literal_max_difference']<3e-10
 diag=read(HERE/'independent_diagnostic_verification.json');assert diag['actual_FA_calls']==72 and diag['independent_SciPy_IC_rows']==5208 and diag['group_index_cells']==26040 and diag['verified_5session_labels']==85266
 compatibility=read(HERE/'actual_default_legacy_compatibility.json');assert compatibility['score_cells_checked']==14850 and compatibility['total_actual_Registry_calls']==60 and compatibility['original_default_and_old_optins_preserved']
 dedup=read(HERE/'runtime/deduplication.json');check(dedup['peer_hashes'])
 assert all(len(dedup['compared'][n])==221 and len(dedup['skipped'][n])==11 for n in p['factors'])
 assert dedup['compared']['alpha101_101'][0]['mean_abs_pearson']>.99
 check(r['original14financial_files_exact']);assert len(r['original14financial_files_exact'])==14
 for store in diag['stores']:
  check({store['snapshot']:store['sha256']})
  with closing(sqlite3.connect(Path(store['snapshot']).as_uri()+'?mode=ro&immutable=1',uri=True))as db:
   assert db.execute('select count(*)from artifacts').fetchone()[0]==6
   assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==6
   assert db.execute('select count(*)from bench_history').fetchone()[0]==0
 links=read(HERE/'closed_storage_deduplication.json')['links'];assert len(links)==8
 for link in links:
  check({link['file']:link['sha256'],link['canonical']:link['sha256']});a=Path(link['file']).stat();b=Path(link['canonical']).stat();assert(a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
 prior=HERE.parent/'alpha101_conditional_native_20261117_v1';manifest=read(prior/'evidence_manifest.json');changes=[]
 for path,digest in manifest['files'].items():
  if sha(path)==digest:continue
  relative=Path(path).relative_to(ROOT)
  candidates=[prior/'closure_owner_sources'/relative,prior/'owner_sources_final'/relative,prior/'owner_sources'/relative,HERE/'prior_documentation'/relative]
  archive=next((x for x in candidates if x.is_file()and sha(x)==digest),None);assert archive is not None,path
  check({str(archive):digest});changes.append(dict(live_owner=path,exact_prior_archive=str(archive),sha256=digest))
 save(HERE/'previous_evidence_custody.json',dict(study=prior.name,previous_manifest_sha256=sha(prior/'evidence_manifest.json'),files_verified=len(manifest['files']),shared_owner_archive_resolutions=changes,old_inputs_and_results_unchanged=True))
 owners=[ROOT/x for x in ['agent/backtest/loaders/alpha101_inputs.py','agent/backtest/loaders/alpha101_inputs.md','agent/tests/test_alpha101_interactions_inputs.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','pyproject.toml']]
 for path in owners:
  target=HERE/'closure_owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target);check({str(path):sha(path)})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status='closed_native_prediction_rejected',local_version='0.1.18',HEAD=p['head'],code_tests_passed=65,new_Registry_definitions=0,native_primary_Registry_calls=1242,native_FA_calls=72,actual_accounts=0,actual_SQLite_benches=0,disabled_factors=6,source_score_cells=601057,independent_IC_rows=5208,independent_group_index_cells=26040,old_interface_score_cells_exact=14850,original14financial_files_exact=True,duplicate_rejections=1,new_direct_source_HTTP=0,web_primary_paper_lookups=1,new_market_SEC_news_action_requests=0,orders=0,services_changed=False,goal_complete=False,independent_OOS=False,production_eligible=False))
 files={str(x):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='seal_final.log'and not x.name.endswith(('-wal','-shm'))}
 for path,digest in dependencies.items():
  if path in files:assert files[path]==digest,path
  files[path]=digest
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),native_FA_calls=72,actual_accounts=0,actual_benches=0,goal_complete=False))
 for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
