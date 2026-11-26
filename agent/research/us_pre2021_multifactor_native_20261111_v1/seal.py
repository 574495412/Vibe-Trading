"""Seal actual completed native diagnostics/accounts while keeping the goal open."""
from pathlib import Path
import os
import hashlib
from common import HERE,ROOT,read,freeze


def main():
    cache={}
    def digest(path):
        stat=Path(path).stat();key=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return cache[key]
    summary=read(HERE/'summary.json')
    assert summary['actual_bench_records']==8 and summary['factor_analysis_calls']==36
    assert not summary['combined_predictive']['predictive_gate'] and not summary['security_history_sensitivity']['predictive_gate']
    refs={}
    for path,expected in read(HERE/'runtime/inputs_price_return_split/prepared.json')['source_and_input_hashes'].items():
        assert digest(path)==expected,path
        refs[path]=expected
    for batch in ['accounts_v1','accounts_price_return_v1','accounts_price_return_v2']:
        for path,expected in read(HERE/'runtime'/batch/'batch_manifest.json')['source_hashes'].items():
            assert digest(path)==expected,path
            refs[path]=expected
        assert len(read(HERE/'runtime'/batch/'research_artifacts_disabled.json'))==11
    cfg=read(HERE/'runtime/inputs_price_return_split/base_config.json')
    for event in cfg['us_corporate_actions']:
        if event.get('source_file') and event.get('source_sha256'):
            assert digest(event['source_file'])==event['source_sha256']
            refs[event['source_file']]=event['source_sha256']
    for path in [ROOT/'AGENTS.md',ROOT/'agent/src/factors/factor_analysis_core.py']:
        refs[str(path)]=digest(path)
    files={str(p.relative_to(HERE)):digest(p) for p in sorted(HERE.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.name!='completion.json'}
    freeze(HERE/'completion.json',dict(scope='Completed existing full3-factor native diagnostics and matched native historical price-return accounts',
        checkpoint_complete=True,broader_goal_complete=False,head=summary.get('head','915f2713e2d5476a26663c69f32c5a9a1d4bea64'),
        files=files,immutable_references=refs,actual_factor_analysis_calls=36,actual_native_accounts=8,actual_bench_rows=8,
        all_current_account_runs_complete=True,earlier_failures_preserved=True,cash_dividends_excluded_by_metric=True,
        predictive_gate_passed=False,independent_oos=False,production_eligible=False,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'immutable references;36 factor diagnostics,8 actual native accounts;goal incomplete')


if __name__=='__main__':main()
