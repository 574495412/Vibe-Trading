"""Seal source-only repurchase research,without changing old studies or services."""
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
    native=read(HERE/'native_results.json');lineage=read(HERE/'lineage_verification.json')
    assert native['status']=='verified_reviewed_issuer_input_only'and lineage['status']=='verified_source_inventory_and_review_lineage'
    assert native['actual_historical_review_admissions']==0 and native['new_benches']==native['new_accounts']==0
    assert lineage['current_authorization_disclosures']==14 and lineage['existing_program_updates']==3
    freeze=read(HERE/'implementation_freeze.json')
    for p,h in {**freeze['owner_hashes'],**freeze['input_dependencies']}.items():assert sha(p)==h,p
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=49,failures=0,errors=0,skipped=0)
    receipts=read(HERE/'reference_receipts.json');assert len(receipts)==9
    for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
    save('process_receipts.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),
        inventory=dict(first_exit_code=1,corrected_session_id=30229,corrected_exit_code=0),
        source_reference=dict(session_id=66753,actual_exit_code=0),
        tests=dict(initial_session_id=45402,initial_exit_code=0,final_session_id=93128,final_exit_code=0,JUnit=counts,XML_sha256=sha(HERE/'required_checks.xml'),log_sha256=sha(HERE/'required_checks.log')),
        native_replay=dict(session_id=38606,actual_exit_code=0),independent_lineage=dict(session_id=46989,actual_exit_code=0),goal_complete=False))
    save('completion.json',dict(status='source_input_checkpoint_complete_broader_research_incomplete',
        reviewed_source_documents=17,current_authorization_disclosures=14,existing_program_updates=3,
        remaining_literal_candidates=269,source_unknowns=368,complete_news_coverage=False,
        actual_historical_review_admissions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        calendar_CAGR=None,max_drawdown=None,goal_complete=False,orders=0,services_changed=False))
    owner_paths=[Path(p)for p in freeze['owner_hashes']]+[ROOT/'agent/backtest/loaders/issuer_repurchase_news.md',ROOT/'agent/src/skills/event-driven/SKILL.md',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']
    for p in owner_paths:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
    assert shutil.disk_usage(HERE).free>1024**3
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in ['evidence_manifest.json','seal.json']}
    save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),goal_complete=False))
    for p,h in files.items():assert sha(p)==h,p
    save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
