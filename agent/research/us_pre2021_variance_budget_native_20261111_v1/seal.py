"""Seal actual native risk-budget evidence; the broad research goal stays open."""
from pathlib import Path
import hashlib
from common import HERE,ROOT,STUDIES,read,save,sha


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
    assert r['actual_native_accounts']==r['actual_initial_bench_rows']==12
    assert len(r['baseline_parity'])==4 and r['disabled_local_clones']==18
    assert not r['frozen_joint_economic_gate_passed'] and not r['broader_goal_complete']
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    old=STUDIES/'equity_variance_budget_native_20261111_v1'
    oldseal=read(old/'completion.json')
    for name in ['run_native.py','stage.py','signal_engine.py','audit_cash.py','target_audit.py']:
        source=old/name;key=str(source.relative_to(ROOT))
        assert digest(source)==oldseal['file_index'][key]['sha256'],name
        refs[str(source)]=digest(source)
    refs[str(old/'completion.json')]=digest(old/'completion.json')
    for cohort in ['early','later']:
        add(read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['source_and_input_hashes'])
        add(read(HERE/'runtime'/f'accounts_{cohort}_v1/batch_manifest.json')['source_hashes'])
    for source in [ROOT/'AGENTS.md',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        refs[str(source)]=digest(source)
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,files=files,immutable_references=refs,
        actual_native_accounts=12,actual_initial_bench_rows=12,new_factor_diagnostics=0,unchanged_diagnostics_reused=True,
        full_baseline_replicas=4,exact_account_parity=True,disabled_local_clones=18,
        frozen_joint_economic_gate_passed=False,independent_oos=False,production_eligible=False,
        HTTP_requests=0,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;12 native accounts/benches;4 exact baseline replicas;joint gate failed;goal incomplete')


if __name__=='__main__':main()
