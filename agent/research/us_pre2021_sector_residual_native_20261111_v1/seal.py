"""Seal the sector-residual native experiment, retaining negative evidence."""
from pathlib import Path
import hashlib
from common import HERE,ROOT,read,save


def main():
    assert not (HERE/'completion.json').exists()
    cache={}
    def digest(path):
        s=Path(path).stat();k=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if k not in cache:cache[k]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[k]
    refs={}
    def add(mapping):
        for p,h in mapping.items():assert digest(p)==h,p;refs[p]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    assert r['actual_native_accounts']==r['actual_initial_bench_rows']==8
    assert r['native_factor_analysis_calls']==16 and len(r['baseline_parity'])==4
    assert not r['frozen_joint_economic_gate_passed'] and not r['predictive_gate_passed']
    for cohort in ['early','later']:
        add(read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['source_and_input_hashes'])
        add(read(HERE/'runtime'/f'accounts_{cohort}_v1/batch_manifest.json')['source_hashes'])
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        refs[str(f)]=digest(f)
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,files=files,immutable_references=refs,
        actual_native_accounts=8,actual_initial_bench_rows=8,native_factor_analysis_calls=16,exact_baseline_replicas=4,
        disabled_local_clones=14,predictive_gate_passed=False,frozen_joint_economic_gate_passed=False,
        independent_oos=False,production_eligible=False,new_market_data_requests=0,source_HTTP_requests=3,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;8 actual native accounts/benches;16 diagnostics;goal incomplete')


if __name__=='__main__':main()
