"""Seal complete controls and UNKNOWN source accounts without upgrading failures."""
from pathlib import Path
import hashlib,sqlite3
from common import HERE,ROOT,read,save

def main():
 assert not (HERE/'evidence_manifest.json').exists()
 cache={}
 def sha(p):
  p=Path(p);s=p.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if key not in cache:cache[key]=hashlib.sha256(p.read_bytes()).hexdigest()
  return cache[key]
 files={str(p):sha(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p.name not in ['evidence_manifest.json','seal.log']}
 by_digest={h:p for p,h in files.items()};refs={};versions=[]
 def add(mapping):
  for path,h in mapping.items():
   if Path(path).exists() and sha(path)==h:refs[path]=h
   else:
    archive=by_digest.get(h);assert archive,('Missing exact version',path,h)
    assert sha(archive)==h;refs[archive]=h;versions.append(dict(original_path=path,expected_sha256=h,archived_evidence_path=archive))
 protocol=read(HERE/'protocol.json');result=read(HERE/'results.json')
 assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
 add(protocol['inputs']);add(read(HERE/'implementation_freeze.json')['source_hashes'])
 for name in ['implementation_repair_v2.json','implementation_repair_v4.json']:add(read(HERE/name)['source_hashes'])
 for folder in ['inputs_recent','inputs_repair_v2','inputs_repair_v4']:
  prep=read(HERE/'runtime'/folder/'prepared.json');add(prep['source_and_input_hashes']);add(prep['markets']['US']['input_hashes'])
 counts=[]
 for batch in ['accounts_v1','accounts_v2','accounts_v3','accounts_v4']:
  out=HERE/'runtime'/batch;add(read(out/'batch_manifest.json')['source_hashes']);completion=read(out/'completion.json')
  assert not completion['source_drift']
  with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
   benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0];artifacts=db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]
   assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
   assert benches==completion['tool_success']
  counts.append(dict(batch=batch,attempts=completion['attempts'],actual_successful_native_accounts=benches,actual_initial_benches=benches,disabled_isolated_artifacts=artifacts))
 assert result['native_attempts']==8 and result['actual_successful_native_accounts']==result['actual_initial_bench_rows']==4
 assert len(result['accounts'])==len(result['matched_baseline_checks'])==4
 assert len(result['failed_accounts'])==4 and result['isolated_artifacts_disabled']==9 and result['source_portfolio_economic_verdict']=='UNKNOWN'
 for a in result['failed_accounts']:assert a['return_evidence']=='UNKNOWN' and a['calendar_cagr'] is None and a['max_drawdown'] is None
 assert not any(a['meets_50_25'] for a in result['accounts']) and not any(a['passed'] for a in result['predictive_gates'])
 assert result['selected_new_candidate'] is None and not result['goal_complete']
 assert '10 passed' in (HERE/'tests.log').read_text()
 receipts=read(HERE/'runtime/inputs_recent/factor_receipts.json');assert len(receipts)==3 and all(a['result']['status']=='ok' for a in receipts)
 timing=read(HERE/'screen_summary.json')['input_verification'];assert timing['weekly_decisions']==183 and timing['market_gate_off_decisions']==13 and timing['future_OHLC_and_market_prefix_invariant']
 for row in read(HERE/'source_version_archives.json'):assert sha(row['archive'])==row['old_sha256']
 source=read(HERE/'source_receipts.json');assert [(r['status']) for r in source if r['status']!=200]==[404,403]
 header=(HERE/'runtime/reference/Clenow_StocksOnTheMove_v2.cs').read_text();assert 'Affero General Public License' in header
 for p in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:refs[str(p)]=sha(p)
 save(HERE/'evidence_manifest.json',dict(files=files,dependencies=refs,exact_source_version_archives=versions,batches=counts,checkpoint_complete=True,broader_goal_complete=False,final_batch_completed_controls=4,final_batch_actual_initial_benches=4,final_batch_incomplete_source_accounts=4,source_portfolio_economic_verdict='UNKNOWN',partial_accounts_not_counted_as_return_evidence=True,exact_prior_control_replicas=4,native_factor_analysis_calls=3,targeted_tests_passed=10,prior_factor_rejection_unchanged=True,original_protocol_and_financial_parameters_unchanged=True,production_eligible=False,independent_oos=False,orders_submitted=0,services_changed=0,new_dividend_requests=0,new_market_requests=0,new_event_requests=0,source_retrieval_failures_retained=[404,403]))
 print('SEALED_WEEKLY_PORTFOLIO',len(files),'files',len(refs),'refs;4complete exact controls,4source accounts UNKNOWN;goal incomplete',flush=True)
if __name__=='__main__':main()
