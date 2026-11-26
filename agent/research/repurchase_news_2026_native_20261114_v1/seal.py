from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,shutil
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'evidence_manifest.json').exists()
 n=read(HERE/'native_results.json');l=read(HERE/'lineage_verification.json');s=read(HERE/'review_summary.json');front=read(HERE/'frontier_audit.json');freeze=read(HERE/'implementation_freeze.json')
 assert n['status']=='verified_2026_reviewed_input_only'and l['status']=='verified_2026_all_literal_candidates_input_only'
 assert n['source_original_replays']==286 and n['current_public_calls']==973 and n['new_retained_old_module_calls']==474 and n['legacy_event_public_calls']==49
 assert l['prior237final_rows_and_clocks_exact']and l['all49terms_and_relations_within_actual_read_intervals']and front['reviewed_literal_candidates']==286 and front['remaining_literal_candidates']==0
 assert n['actual_historical_review_admissions']==0
 counts={k:sum(int(x.get(k,0))for x in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']};assert counts==dict(tests=73,failures=0,errors=0,skipped=0)
 for name in ['checks_process_receipt.json','native_process_receipt.json','lineage_process_receipt.json']:assert read(HERE/name)['actual_exit_code']==0
 for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
 assert not list(HERE.rglob('*.db'))and not list(HERE.rglob('*.sqlite'))
 save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),preparation=dict(actual_tool_exit_code=0),checks=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=65552,JUnit=counts,new_distinct_cases=8),native=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=14978),independent_lineage=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0),full_frontier_audit=dict(actual_tool_exit_code=0,session_id=42438,source_records=6229),new_HTTP=0,new_accounts=0,new_benches=0,goal_complete=False))
 save('completion.json',dict(status='all286literal_candidates_reviewed_broader_economic_research_incomplete',new_reviewed_documents=49,new_states=s['new_states'],total_reviewed_documents=286,union_states=s['union_states'],
  final_documents='documents.json',final_relations='relations.json',final_terms='terms.json',final_manual_reviews='manual_reviews.json',final_union_documents='union_documents.json',final_union_relations='union_relations.json',final_union_terms='union_terms.json',
  prior237final_rows_and_clocks_exact=True,remaining_full_window_literal_candidates=0,full_news_coverage=False,independent_economic_episodes_certified=False,unresolved_source_records=368,actual_historical_review_admissions=0,new_test_executions=73,new_distinct_tests=8,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
 for p in map(Path,freeze['owner_hashes']):
  dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
 assert shutil.disk_usage(HERE).free>1024**3
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
 for p,h in files.items():assert sha(p)==h,p
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False));print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
