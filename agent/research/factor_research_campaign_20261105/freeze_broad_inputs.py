"""Seal completed data/input work without claiming economic promotion."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while chunk:=f.read(1024*1024):h.update(chunk)
    return h.hexdigest()
def save(p,d):
    with Path(p).open('x') as f:json.dump(d,f,indent=2,sort_keys=True);f.write('\n')


def snapshot(folder, target, status):
    files={str(p):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(folder.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and p!=target}
    receipt_checks=0
    for name in files:
        path=Path(name)
        if not path.name.endswith('.receipt.json'):continue
        receipt=read(path)
        if not receipt.get('sha256'):continue
        stem=path.name[:-len('.receipt.json')]
        candidates=[Path(receipt['file'])] if receipt.get('file') else [path.with_name(stem+ext) for ext in ('','.html','.json','.csv','.zip')]
        matching=[p for p in candidates if str(p) in files and files[str(p)]['sha256']==receipt['sha256']]
        if not matching:raise ValueError('Capture body/receipt mismatch: '+name)
        receipt_checks+=1
    result={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':status,
        'files':files,'file_count':len(files),'bytes':sum(r['bytes'] for r in files.values()),
        'capture_receipt_bodies_verified':receipt_checks,'orders_enabled':False,
        'economic_candidate_admitted':False,'goal_achieved':False}
    save(target,result)
    return {'path':str(target),'sha256':sha(target),'file_count':len(files),'capture_receipts_verified':receipt_checks}


def run():
    study=HERE.parent/'broad_factor_inputs_20261105_v1';audit=HERE.parent/'broad_universe_source_audit_20261105_v1'
    verification=read(study/'verification.json')
    if verification['status']!='PASS_INDEPENDENT_INPUT_ARITHMETIC_AND_RANK_DIAGNOSTICS':raise ValueError('Input audit missing')
    for path,digest in verification['sources'].items():
        if sha(path)!=digest:raise ValueError('Audited input changed')
    safe=read(HERE/'broad_input_safety_check.json')
    if safe['changed_protected_files'] or not all(safe['prior_completion_receipts_unchanged'].values()):raise ValueError('Protected history changed')
    a=snapshot(audit,audit/'audit_checkpoint.json','SOURCE_CHECKPOINT_EXECUTION_ADMISSION_STILL_PENDING')
    b=snapshot(study,study/'input_completion.json','INPUT_ARITHMETIC_AND_DEPENDENCE_STUDY_COMPLETE_NOT_ECONOMIC_VALIDATION')
    save(HERE/'broad_input_checkpoint.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'source_audit':a,'factor_input_study':b,'safety_check_sha256':sha(HERE/'broad_input_safety_check.json'),
        'orders_enabled':False,'economic_goal_met':False})
    print({'source_audit':a,'factor_inputs':b})


if __name__=='__main__':run()
