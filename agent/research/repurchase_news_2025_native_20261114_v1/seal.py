"""Seal reviewed2025native input evidence,not a strategy/account result."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,shutil
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'evidence_manifest.json').exists()
 native=read(HERE/'native_results.json');lineage=read(HERE/'lineage_verification.json');summary=read(HERE/'review_summary.json');checks=read(HERE/'reused_checks.json');freeze=read(HERE/'implementation_freeze.json')
 assert native['status']=='verified_2025_reviewed_input_only'and lineage['status']=='verified_2025_complete_candidate_year_input_only'
 assert native['current_public_calls']==659 and native['legacy_event_public_calls']==65 and native['source_original_replays']==237
 assert native['actual_historical_review_admissions']==0 and lineage['prior172final_scoped_rows_and_clocks_exact']and lineage['all65terms_and_relations_within_actual_read_intervals']
 assert checks['JUnit']==dict(tests=65,failures=0,errors=0,skipped=0)and checks['actual_original_exit_code']==0 and checks['new_test_executions']==0
 assert read(HERE/'native_process_receipt.json')['actual_exit_code']==0 and read(HERE/'lineage_process_receipt.json')['actual_exit_code']==0
 for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
 assert not list(HERE.rglob('*.db'))and not list(HERE.rglob('*.sqlite'))
 save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),marker_preflight=dict(actual_tool_exit_code=1,reason='HCAambiguousstartrejectedbeforedataandnativecalls'),corrected_preparation=dict(actual_tool_exit_code=0),prior65case_checks=dict(reused_exact_hash=True,new_executions=0),native_replay=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=19364),independent_lineage=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0),new_HTTP=0,new_accounts=0,new_benches=0,goal_complete=False))
 save('completion.json',dict(status='2025candidate_year_review_complete_broader_research_incomplete',new_reviewed_documents=65,new_states=summary['new_states'],total_reviewed_documents=237,union_states=summary['union_states'],
  final_documents='documents.json',final_relations='relations.json',final_terms='terms.json',final_manual_reviews='manual_reviews.json',final_union_documents='union_documents.json',final_union_relations='union_relations.json',final_union_terms='union_terms.json',
  prior172final_scoped_rows_and_clocks_exact=True,remaining_full_window_literal_candidates=49,full_news_coverage=False,actual_historical_review_admissions=0,new_test_executions=0,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
 for p in map(Path,freeze['owner_hashes']):
  dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
 assert shutil.disk_usage(HERE).free>1024**3
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
 for p,h in files.items():assert sha(p)==h,p
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False));print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
