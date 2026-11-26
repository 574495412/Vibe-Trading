"""Seal completed local evidence; never produces financial results."""
from pathlib import Path
from datetime import datetime, timezone
import difflib, hashlib, json, shutil

HERE = Path(__file__).resolve().parent
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v): Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'seal.json').exists()
    assert shutil.disk_usage(HERE).free >= 1024**3
    scope = []
    for path,h in read(HERE/'owner_before_manifest.json').items():
        before = HERE/'owner_before'/Path(path).name
        assert sha(before) == h
        old = before.read_text().splitlines(keepends=True); new = Path(path).read_text().splitlines(keepends=True)
        diff = ''.join(difflib.unified_diff(old,new,fromfile=str(before),tofile=path))
        target = HERE/('scope_'+Path(path).stem+'.diff'); target.write_text(diff)
        ops = difflib.SequenceMatcher(a=old,b=new,autojunk=False).get_opcodes()
        scope.append(dict(owner=path,before_sha256=h,current_sha256=sha(path),patch_file=target.name,patch_sha256=sha(target),old_lines=len(old),unchanged_old_lines=sum(b-a for tag,a,b,c,d in ops if tag=='equal'),delta_hunks=sum(tag!='equal' for tag,*_ in ops),scope='Reviewed delta to saved preexisting dirty owner;no checkout/reset of earlier changes'))
    save(HERE/'scope_audit.json',dict(owners=scope,previous_core_parity=read(HERE/'registry_default_parity.json')['values_cells_compared']))
    frozen = read(HERE/'implementation_freeze_v2.json')
    hashes = {**frozen['owner_hashes'],**frozen['input_hashes'],**read(HERE/'runtime/analysis/additional_input_hashes.json')}
    for path,h in hashes.items(): assert sha(path)==h,path
    result = read(HERE/'screen_results.json'); audit = read(HERE/'independent_verification.json')
    assert result['actual_factor_analysis_calls']==3 and not result['conditional_account_admission']
    assert audit['actual_SQLite_status']=='disabled' and audit['actual_bench_rows']==0
    entries = []
    for path in sorted(HERE.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or path.suffix=='.pyc' or path.name.endswith(('-wal','-shm')) or path.name in {'seal_manifest.json','seal.json'}: continue
        entries.append(dict(path=str(path.relative_to(HERE)),bytes=path.stat().st_size,sha256=sha(path)))
    save(HERE/'seal_manifest.json',dict(files=entries))
    for entry in entries: assert sha(HERE/entry['path'])==entry['sha256']
    for path,h in hashes.items(): assert sha(path)==h,path
    result = dict(status='SEALED_NEGATIVE_OR_INPUT_NOT_ADMITTED',sealed_at=datetime.now(timezone.utc).isoformat(),files=len(entries),logical_bytes=sum(x['bytes'] for x in entries),manifest_sha256=sha(HERE/'seal_manifest.json'),effective_implementation_freeze='implementation_freeze_v2.json',verified_frozen_dependency_paths=len(hashes),native_factor_analysis_calls=3,new_funded_accounts=0,actual_bench_rows=0,account_CAGR=None,account_max_drawdown=None,goal_complete=False,free_disk_bytes=shutil.disk_usage(HERE).free)
    save(HERE/'seal.json',result); print(json.dumps(result),flush=True)

if __name__=='__main__': main()
