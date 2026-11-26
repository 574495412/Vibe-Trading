"""Seal only this completed engineering study;prior studies remain immutable."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil,difflib

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'evidence_manifest.json').exists()
    r=read(HERE/'native_results.json');v=read(HERE/'independent_verification.json')
    assert r['status']=='complete'and v['actual_completed_runs']==v['actual_initial_bench_rows']==4
    assert v['synthetic_funded_rows_checked']==16 and v['synthetic_fills_independently_checked']==24
    assert read(HERE/'test_receipt.json')['passed']==137
    for group in ['owner_hashes','input_hashes']:
        for p,h in read(HERE/'implementation_freeze.json')[group].items():assert sha(p)==h,p
    for p,h in read(HERE/'owner_before_manifest.json').items():
        before=HERE/'owner_before'/Path(p).name;assert sha(before)==h
        diff=''.join(difflib.unified_diff(before.read_text().splitlines(keepends=True),Path(p).read_text().splitlines(keepends=True),fromfile=str(before),tofile=p))
        (HERE/('delta_'+Path(p).stem+'.diff')).write_text(diff)
    source=HERE.parent/'turtle_source_native_20261114_v1'
    for p,h in read(source/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    assert shutil.disk_usage(HERE).free>1024**3
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and '__pycache__'not in p.parts and not p.name.endswith(('-wal','-shm'))and p.name not in {'evidence_manifest.json','seal.json'})
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files={str(p):sha(p)for p in files},logical_bytes=sum(p.stat().st_size for p in files),new_Turtle_strategy_accounts=0,new_factor_analysis_calls=0,new_accepted_alphas=0,goal_complete=False))
    for p,h in read(HERE/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    summary=dict(status='SEALED_ENGINEERING_ONLY',files=len(files),logical_bytes=sum(p.stat().st_size for p in files),manifest_sha256=sha(HERE/'evidence_manifest.json'),actual_native_runs=4,actual_initial_benches=4,source_strategy_accounts=0,new_alpha_return_evidence=False,goal_complete=False,free_disk_bytes=shutil.disk_usage(HERE).free)
    save(HERE/'seal.json',summary);print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
