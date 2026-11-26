"""Seal verified policy-event inputs and retain all rejected preflight evidence."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import shutil
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not (HERE/'evidence_manifest.json').exists()
    result=read(HERE/'results.json');assert result['status']=='verified_conditional_raw_input_only'
    assert result['new_funded_accounts']==result['new_benches']==0
    freeze=read(HERE/'implementation_freeze_v3.json')
    for p,h in {**freeze['owner_hashes'],**freeze['source_hashes']}.items():assert sha(p)==h,p
    before=read(HERE/'native_reader_rejection.json')['previous_native_parquet_sha256']
    assert sha(HERE/'runtime/usmpd_observations.parquet')==before
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks_v3.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=40,failures=0,errors=0,skipped=0)
    save('test_exit_receipt.json',dict(recorded_at=datetime.now(timezone.utc).isoformat(),actual_tool_observed_exit_code=0,session_id=87379,JUnit=counts,XML_sha256=sha(HERE/'required_checks_v3.xml'),log_sha256=sha(HERE/'required_checks_v3.log'),checks_finished_before_final_input_verification=True))
    save('reading_and_runtime_status.json',dict(actual_final_input_exit_code=0,final_session_id=64813,source_code_not_executed=True,workbook_not_modified=True,full_paper_PDF_not_requested_or_read=True,default_historical_rows=0,final_native_numeric_output_byte_exact_to_pre_reader_failure=True,goal_complete=False))
    owners=HERE/'owner_sources'
    for p in [Path(p)for p in freeze['owner_hashes']]+[ROOT/'agent/backtest/loaders/usmpd.md',ROOT/'agent/src/skills/macro-analysis/SKILL.md',ROOT/'agent/src/skills/event-driven/SKILL.md']:
        target=owners/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(p.read_bytes())
    assert shutil.disk_usage(HERE).free>1024**3
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and p.name not in ['evidence_manifest.json','seal.json']}
    save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),new_funded_accounts=0,new_benches=0,goal_complete=False))
    for p,h in files.items():assert sha(p)==h,p
    save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
