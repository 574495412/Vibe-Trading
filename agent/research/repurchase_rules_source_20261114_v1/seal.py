from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'evidence_manifest.json').exists();audit=read(HERE/'rules_audit.json');receipts=read(HERE/'reference_receipts.json');assert len(receipts)==6 and audit['captured_native_HTTP_successes']==6 and not audit['source_code_executed']
 for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
 save('completion.json',dict(status='pinned_rule_audit_complete_native_adaptation_not_yet_implemented',repository=audit['repository'],commit=audit['commit'],native_HTTP_successes=6,AST_parses=3,source_code_executed=False,exact_classic_replication_supported=False,exact_weekly_replication_supported=False,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False))
 save('process_receipts.json',dict(capture_tree=dict(actual_tool_exit_code=0,session_id=15906),capture_examples=dict(actual_tool_exit_code=0,session_id=34698),initial_reader=dict(actual_tool_exit_code=1,reason='systempythonmissingbs4'),project_venv_reader=dict(actual_tool_exit_code=0),audit_rules=dict(actual_tool_exit_code=0),orders=0,services_changed=False))
 files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']};save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
 for p,h in files.items():assert sha(p)==h,p
 save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False));print('SEALED_RULES',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
