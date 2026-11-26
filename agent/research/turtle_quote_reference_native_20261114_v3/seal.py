"""Seal completed native quote-reference evidence without changing accounts."""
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
    assert read(HERE/'independent_account_verification.json')['status']=='verified'
    assert read(HERE/'independent_input_verification.json')['status']=='verified'
    receipt=read(HERE/'preflight_receipt.json');assert receipt['actual_exit_code']==0
    for p,h in receipt['source_hashes'].items():assert sha(p)==h,p
    assert sha(HERE/'required_checks.xml')==receipt['xml_sha256']
    assert sha(HERE/'required_checks.log')==receipt['log_sha256']
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=237,failures=0,errors=0,skipped=0)
    frozen=read(HERE/'execution_freeze_v2.json')
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes'],**read(HERE/'runtime/execution_input_hashes.json')}.items():assert sha(p)==h,p
    for p,h in read(HERE/'dispatch_failure.json')['staged_synthetic_input_hashes'].items():assert sha(ROOT/p)==h
    old=[]
    for name in ['turtle_system2_native_20261114_v1','turtle_system2_cash_claim_native_20261114_v2']:
        manifest=HERE.parent/name/'evidence_manifest.json';data=read(manifest)
        for p,h in data['files'].items():assert sha(p)==h,p
        old.append(dict(study=name,manifest_sha256=sha(manifest),files_checked=len(data['files'])))
    save('prior_seal_readback.json',dict(status='verified',studies=old))
    support=HERE/'post_result_support';support.mkdir()
    owner=ROOT/'agent/backtest/loaders/us_quote_reference.md';(support/owner.name).write_bytes(owner.read_bytes())
    assert shutil.disk_usage(HERE).free>1024**3
    files={str(p):sha(p)for p in sorted(HERE.rglob('*'))if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in ['evidence_manifest.json','seal.json']}
    save('evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,logical_bytes=sum(Path(p).stat().st_size for p in files),source_standard_rejected=True,source_stress='UNKNOWN',goal_complete=False))
    for p,h in files.items():assert sha(p)==h,p
    save('seal.json',dict(status='sealed_and_read_back',files=len(files),manifest_sha256=sha(HERE/'evidence_manifest.json'),goal_complete=False))
    print('SEALED',len(files),sha(HERE/'evidence_manifest.json'))
if __name__=='__main__':main()
