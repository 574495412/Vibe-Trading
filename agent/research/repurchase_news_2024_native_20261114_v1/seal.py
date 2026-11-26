"""Seal final scoped input and preserved attempts;not account evidence."""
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
 native=read(HERE/'native_results.json');scoped=read(HERE/'scoped_native_results.json');lineage=read(HERE/'lineage_verification.json');summary=read(HERE/'review_summary.json')
 assert native['status']=='verified_2024_reviewed_input_only'and scoped['status']=='verified_additive_RJF_rescope'and lineage['status']=='verified_2024_complete_candidate_year_input_only'
 assert native['source_original_replays']==172 and native['native_current_public_calls']==784 and native['retained_old_public_calls']==234 and native['legacy_event_public_calls']==55
 assert scoped['total_current_calls_across_original_and_rescope']==794 and scoped['total_legacy_calls_across_original_and_rescope']==56
 assert summary['union_reviewed_documents']==172 and native['actual_historical_review_admissions']==scoped['actual_historical_review_admissions']==0
 assert lineage['prior117review_rows_and_clocks_exact']and lineage['all_final_terms_and_relations_within_read_intervals']
 freeze=read(HERE/'implementation_freeze.json');deps={**freeze['owner_hashes'],**freeze['input_hashes'],**read(HERE/'scoped_implementation_freeze.json')['files']}
 for p,h in deps.items():assert sha(p)==h,p
 counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']};assert counts==dict(tests=65,failures=0,errors=0,skipped=0)
 for name in ['checks_process_receipt.json','native_process_receipt.json','scoped_native_process_receipt.json','lineage_process_receipt.json']:assert read(HERE/name)['actual_exit_code']==0
 assert not list(HERE.rglob('*.db'))and not list(HERE.rglob('*.sqlite'))
 save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),
  first_preparation=dict(actual_tool_exit_code=1,reason='TRMBoutside-termsevidenceassert'),second_preparation=dict(actual_tool_exit_code=1,reason='GenericTRMBstartmatchedappointment;markerrefined'),corrected_preparation=dict(actual_tool_exit_code=0),
  final_scope_preflight=dict(initial_exit_code=1,RJF_rescope_preserved=True,original_native_started_before_preflight_failure_was_respected=True,final_all55_scope_check_passed=True),
  checks=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=77513,JUnit=counts,new_distinct_cases=2,prior_distinct_cases=63),
  original_native_technical_projection=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=85829,original_broad_RJF_not_final_review_scope=True),
  additive_RJF_projection=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0,session_id=82033,current_calls=10,legacy_calls=1,other54unchanged_cases_reused=True),
  independent_final_lineage=dict(actual_subprocess_exit_code=0,actual_tool_exit_code=0),new_HTTP=0,new_accounts=0,new_benches=0,goal_complete=False))
 save('completion.json',dict(status='2024candidate_year_final_scoped_review_complete_broader_research_incomplete',new_reviewed_documents=55,new_states=summary['new_states'],total_reviewed_documents=172,union_states=summary['union_states'],
  final_documents='documents.json',final_relations='scoped_relations.json',final_terms='scoped_terms.json',final_manual_reviews='scoped_manual_reviews.json',final_union_documents='union_documents.json',final_union_relations='scoped_union_relations.json',final_union_terms='scoped_union_terms.json',
  original_inputs_and_failed_preparation_retained=True,remaining_full_window_literal_candidates=114,full_news_coverage=False,actual_historical_review_admissions=0,
  new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
 for p in [Path(p)for p in freeze['owner_hashes']]:
  dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
 assert shutil.disk_usage(HERE).free>1024**3
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
 save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
 for p,h in files.items():assert sha(p)==h,p
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
 print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
