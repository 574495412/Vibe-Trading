"""Seal terminal reviewed-news input evidence;never a funded result."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'evidence_manifest.json').exists()
 native=read(HERE/'native_results.json');lineage=read(HERE/'lineage_verification.json');summary=read(HERE/'review_summary.json')
 assert native['status']=='verified_2023_reviewed_input_only'and lineage['status']=='verified_2023_complete_candidate_year_input_only'
 assert native['source_original_replays']==117 and native['native_current_public_calls']==690 and native['retained_old_public_calls']==120 and native['legacy_event_public_calls']==57
 assert summary['union_reviewed_documents']==117 and native['actual_historical_review_admissions']==0
 assert lineage['prior60review_rows_and_clocks_exact']and lineage['retained_pre_extension_owner_exact']
 freeze=read(HERE/'implementation_freeze.json')
 for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
 counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
 assert counts==dict(tests=63,failures=0,errors=0,skipped=0)
 for filename in ['checks_process_receipt.json','native_process_receipt.json','lineage_process_receipt.json']:assert read(HERE/filename)['actual_exit_code']==0
 assert not list(HERE.rglob('*.db'))and not list(HERE.rglob('*.sqlite'))
 save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),
  initial_checks=dict(actual_tool_exit_code=None,JUnit_retained=True,reason='orchestrator_did_not_print_running_tool_handle'),
  terminal_checks=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=53075,JUnit=counts),
  native_replay=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=44411),independent_lineage=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0),
  new_distinct_tests=5,total_distinct_checks=63,repeated_suite_bodies_observed_via_JUnit=126,new_source_HTTP_requests=0,new_accounts=0,new_benches=0,goal_complete=False))
 save('completion.json',dict(status='2023candidate_year_review_complete_broader_research_incomplete',
  new_reviewed_documents=57,new_states=summary['new_states'],total_reviewed_documents=117,union_states=summary['union_states'],
  remaining_full_window_literal_candidates=169,full_news_coverage=False,actual_historical_review_admissions=0,
  source_effectiveness_assumptions_not_executions=True,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
  calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
 for p in [Path(p)for p in freeze['owner_hashes']]:
  dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
 assert shutil.disk_usage(HERE).free>1024**3
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
 for p,h in files.items():assert sha(p)==h,p
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
