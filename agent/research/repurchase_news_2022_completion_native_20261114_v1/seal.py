"""Seal completed2022candidate-year input evidence,not a funded result."""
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
    assert not(HERE/'evidence_manifest.json').exists()
    native=read(HERE/'native_results.json');lineage=read(HERE/'lineage_verification.json');summary=read(HERE/'review_summary.json')
    assert native['status']=='verified_2022_reviewed_input_only'and lineage['status']=='verified_2022_complete_candidate_year_input_only'
    assert summary['union_reviewed_documents']==60 and native['actual_historical_review_admissions']==0
    freeze=read(HERE/'implementation_freeze.json')
    for p,h in {**freeze['owner_hashes'],**freeze['input_hashes']}.items():assert sha(p)==h,p
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks_v2.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=58,failures=0,errors=0,skipped=0)
    assert not list(HERE.rglob('*.db'))and not list(HERE.rglob('*.sqlite'))
    save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),
        initial_checks=dict(session_id=18321,actual_exit_code=2,test_body_executions=0),
        final_checks=dict(session_id=59206,actual_exit_code=0,JUnit=counts,XML_sha256=sha(HERE/'required_checks_v2.xml'),log_sha256=sha(HERE/'required_checks_v2.log')),
        native_replay=dict(session_id=34715,actual_exit_code=0),independent_lineage=dict(actual_exec_exit_code=0,log_sha256=sha(HERE/'verify_lineage.log')),
        source_HTTP_requests=0,new_accounts=0,new_benches=0,goal_complete=False))
    save('completion.json',dict(status='2022candidate_year_review_complete_broader_research_incomplete',
        new_reviewed_documents=43,new_states=summary['new_states'],total_reviewed_documents=60,union_states=summary['union_states'],
        remaining_full_window_literal_candidates=226,full_news_coverage=False,actual_historical_review_admissions=0,
        source_effectiveness_assumptions_not_executions=True,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
    for p in [Path(p)for p in freeze['owner_hashes']]+[ROOT/'agent/backtest/loaders/issuer_repurchase_news.md']:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    assert shutil.disk_usage(HERE).free>1024**3
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
    save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
    for p,h in files.items():assert sha(p)==h,p
    save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
