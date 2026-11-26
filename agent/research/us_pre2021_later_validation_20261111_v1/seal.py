"""Seal actual native later-period evidence and preserved failures."""
from pathlib import Path
import hashlib
from common import HERE,ROOT,read,freeze


def main():
    cache={}
    def digest(path):
        s=Path(path).stat();k=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if k not in cache:cache[k]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[k]
    summary=read(HERE/'summary.json');audit=read(HERE/'verification.json')
    assert summary['actual_native_accounts']==summary['actual_bench_records']==8
    assert summary['final_factor_analysis_calls']==30
    assert not summary['predictive_gate_passed'] and not summary['broader_goal_complete']
    refs={}
    def add(mapping):
        for p,expected in mapping.items():
            assert digest(p)==expected,p
            refs[p]=expected
    protocol=read(HERE/'protocol.json')
    for key in ['source_hashes','owner_hashes','frozen_input_hashes']:add(protocol[key])
    for folder in ['inputs_account','inputs_benchmark_complete','inputs_account_v2']:
        add(read(HERE/'runtime'/folder/'prepared.json')['source_and_input_hashes'])
    for batch in ['accounts_v1','accounts_v2']:
        add(read(HERE/'runtime'/batch/'batch_manifest.json')['source_hashes'])
        assert len(read(HERE/'runtime'/batch/'research_artifacts_disabled.json'))==11
    for p in [ROOT/'AGENTS.md',ROOT/'agent/src/factors/factor_analysis_core.py']:
        refs[str(p)]=digest(p)
    files={str(p.relative_to(HERE)):digest(p) for p in sorted(HERE.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.name!='completion.json'}
    freeze(HERE/'completion.json',dict(
        scope='Unchanged original505 candidate later-period native diagnostics and cash-dividend-excluded net accounts',
        checkpoint_complete=True,broader_goal_complete=False,head=summary['head'],
        files=files,immutable_references=refs,actual_final_native_accounts=8,actual_final_bench_rows=8,
        final_factor_analysis_calls=30,total_factor_calls_including_pre_repair=60,
        initial_failed_native_attempts=4,all_final_accounts_complete=True,
        input_repair='Actual held GPS ticker rename only; cached sources, no HTTP',
        source_conditioned=True,independent_oos=False,predictive_gate_passed=False,
        lower_drawdown_than_SPY=False,production_eligible=False,
        HTTP_requests=0,orders_submitted=0,services_changed=0,disabled_local_clones=22))
    print('SEALED',len(files),'files,',len(refs),'immutable refs;8 final native accounts/benches;30 final diagnostics;goal incomplete')


if __name__=='__main__':main()
