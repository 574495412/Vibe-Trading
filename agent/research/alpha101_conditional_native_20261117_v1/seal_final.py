"""Seal actual failed prediction evidence without changing prior studies."""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import shutil,sqlite3
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'evidence_manifest.json').exists()
 deps={}
 def check(files):
  for path,digest in files.items():
   path=str(path);assert sha(path)==digest,path
   if path in deps:assert deps[path]==digest,path
   deps[path]=digest
 p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');r=read(HERE/'results.json')
 for group in ['files','input_hashes','raw_input_hashes']:check(f[group])
 assert sha(HERE/'protocol.json')==f['input_hashes'][str(HERE/'protocol.json')]
 assert r['native_FA_calls']==36 and r['primary_native_Registry_calls']==621 and r['causal_recompute_Registry_calls']==18 and r['compatibility_Registry_calls']==42
 assert r['native_accounts']==r['actual_SQLite_benches']==r['new_Registry_definitions']==0
 assert r['isolated_factors_disabled']==3 and r['conditional_accounts_unstarted']and r['funded_CAGR']is None and r['funded_max_drawdown']is None
 assert all(x['decision']=='reject_predictive'and x['account_calendar_cagr']is None for x in r['candidates'])
 assert '39 passed'in(HERE/'tests.log').read_text()and 'IsADirectoryError'in(HERE/'freeze_failure_v1.log').read_text()
 screen=read(HERE/'screen_results.json');assert screen['actual_Registry_errors']==0
 assert all(not x['predictive_gate']and not x['conditional_account_admission']for x in screen['states'].values())
 receipts=read(HERE/'runtime/factor_receipts.json');assert len(receipts)==36 and all(x['result']['status']=='ok'for x in receipts)
 docs=read(HERE/'native_doc_readback.json');assert len(docs)==7 and all(x['result']['status']=='ok'and not x['result']['truncated']for x in docs)
 reuse=read(HERE/'source_reuse.json');assert not reuse['notebook_executed']and not reuse['new_direct_source_HTTP']
 assert sha(reuse['paper_path'])==reuse['paper_sha256'];check({reuse['github_source']['path']:reuse['github_source']['sha256']})
 scores=read(HERE/'independent_score_verification.json');assert scores['source_support_cells']==307395 and scores['finite_score_cells']==300706 and all(x==0 for x in scores['maximum_score_errors'].values())
 assert scores['original_OHLC_cells_exact']==3356100 and scores['original_volume_cells_exact']==839025 and scores['latest_argmax_tie_cases']==646
 diag=read(HERE/'independent_diagnostic_verification.json');assert diag['actual_FA_calls']==36 and diag['independent_SciPy_IC_rows']==2604 and diag['group_index_cells']==13020 and diag['verified_5session_labels']==85266
 compat=read(HERE/'actual_default_legacy_compatibility.json');assert compat['score_cells_checked']==10395 and compat['total_actual_Registry_calls']==42
 assert compat['original_default_and_old_optins_preserved']
 dedup=read(HERE/'runtime/deduplication.json');assert all(not x for x in dedup['duplicate'].values())
 assert all(len(dedup['compared'][n])==218 and len(dedup['skipped'][n])==11 for n in p['factors'])
 check(dedup['peer_hashes'])
 check(r['original14financial_files_exact']);assert len(r['original14financial_files_exact'])==14
 for store in diag['stores']:
  check({store['snapshot']:store['sha256']})
  with closing(sqlite3.connect(Path(store['snapshot']).as_uri()+'?mode=ro&immutable=1',uri=True))as db:
   assert db.execute('select count(*)from artifacts').fetchone()[0]==3
   assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==3
   assert db.execute('select count(*)from bench_history').fetchone()[0]==0
 # Resolve shared owner changes to exact historical archives; never overwrite
 # a prior seal, financial result, UNKNOWN or failed source record.
 custody=[]
 for study in ['alpha101_volume_range_native_20261117_v1','bensdorp_mrl_successor_native_20261117_v2']:
  folder=HERE.parent/study;old=read(folder/'evidence_manifest.json');changes=[]
  for path,digest in old['files'].items():
   current=Path(path)
   if sha(current)==digest:continue
   relative=current.relative_to(ROOT)
   choices=[folder/'owner_sources'/relative,folder/'runtime/accounts_v1/owner_sources'/relative,HERE/'prior_documentation'/relative]
   archive=next((x for x in choices if x.is_file()and sha(x)==digest),None)
   assert archive is not None,(study,path)
   check({str(archive):digest});changes.append(dict(live_owner=path,exact_prior_archive=str(archive),sha256=digest))
  custody.append(dict(study=study,manifest_sha256=sha(folder/'evidence_manifest.json'),files_verified=len(old['files']),shared_owner_archive_resolutions=changes,original_inputs_and_results_unchanged=True))
 save(HERE/'previous_evidence_custody.json',custody)
 owners=[ROOT/x for x in ['agent/backtest/loaders/alpha101_inputs.py','agent/backtest/loaders/alpha101_inputs.md','agent/tests/test_alpha101_conditional_inputs.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','pyproject.toml']]
 for path in owners:
  archive=HERE/'closure_owner_sources'/path.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,archive);check({str(path):sha(path)})
 save(HERE/'closure.json',dict(at=datetime.now(timezone.utc).isoformat(),status='closed_native_prediction_rejected',local_version='0.1.18',HEAD=p['head'],code_tests_passed=39,new_Registry_definitions=0,native_primary_Registry_calls=621,native_FA_calls=36,actual_accounts=0,actual_SQLite_benches=0,disabled_factors=3,source_score_cells=300706,independent_IC_rows=2604,independent_group_index_cells=13020,old_interface_score_cells_exact=10395,original14financial_files_exact=True,new_direct_source_HTTP=0,web_metadata_lookups=1,new_market_SEC_news_action_requests=0,orders=0,services_changed=False,goal_complete=False,independent_OOS=False,production_eligible=False))
 files={str(x):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='seal_final.log'and not x.name.endswith(('-wal','-shm'))}
 for path,digest in deps.items():
  if path in files:assert files[path]==digest,path
  files[path]=digest
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,unique_files=len(files),native_FA_calls=36,actual_accounts=0,actual_benches=0,goal_complete=False))
 for path,digest in read(HERE/'evidence_manifest.json')['files'].items():assert sha(path)==digest,path
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
