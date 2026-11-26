"""Seal successful accounts, unsupported-event failures and input hashes together."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib
import sqlite3
from common import HERE,ROOT,read,save,sha


def main():
    assert not (HERE/'seal_manifest.json').exists()
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');refs={};cache={}
    def digest(path):
        path=Path(path);s=path.stat();key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:cache[key]=hashlib.sha256(path.read_bytes()).hexdigest()
        return cache[key]
    def verify(mapping):
        for path,h in mapping.items():assert digest(path)==h,path;refs[path]=h
    assert r['native_attempts']==12 and r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8
    assert len(r['unknown_return_accounts'])==4 and len(r['original_financial_parity'])==6
    assert r['native_factor_analysis_calls']==r['independent_IC_checks']==r['independent_group_curve_checks']==36
    assert r['independent_scalar_stock_months']==33407 and r['primary_25_25_status'] is None
    assert r['candidate_rejected'] and not r['predictive_gate']
    assert '18 passed' in (HERE/'tests.log').read_text()
    verify({x['path']:x['sha256'] for x in p['inputs'].values()})
    for cohort in p['cohorts']:
        prep=read(HERE/f'runtime/inputs_{cohort}/prepared.json')
        verify(prep['source_and_input_hashes']);verify(prep['markets']['US']['input_hashes'])
        folder=HERE/f'runtime/accounts_{cohort}_v1'
        verify(read(folder/'batch_manifest.json')['source_hashes'])
        assert read(folder/'completion.json')['attempts']==4
        assert len(read(folder/'disable_receipts.json'))==8
        assert read(folder/'lifecycle_readback.json')['all_disabled']
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==r['bench_counts'][cohort]
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    for path in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        refs[str(path)]=digest(path)
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,
        actual_native_attempts=12,actual_complete_native_accounts=8,actual_initial_bench_rows=8,unknown_return_accounts=4,
        cached_full_controls=6,exact_common_financial_replicas=6,native_factor_analysis_calls=36,independent_IC_and_group_checks=36,
        scalar_stock_month_oracles=33407,tests_passed=18,disabled_research_clones=24,
        candidate_rejected=True,shorter_window_standard_25_25=True,full_continuous_25_25=None,
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,new_source_requests=1,
        orders_submitted=0,services_changed=0))
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts
           and f.name not in ('seal_manifest.json','seal_verification.json') and not f.name.endswith(('.pyc','-wal','-shm'))}
    save(HERE/'seal_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,immutable_references=refs,
        excluded_ephemeral=['__pycache__','*.pyc','SQLite WAL/SHM'],goal_complete=False))
    # Fresh independent reads, without the inode cache used for preparation.
    for path,h in files.items():assert sha(HERE/path)==h,path
    for path,h in refs.items():assert sha(path)==h,path
    save(HERE/'seal_verification.json',dict(manifest_sha256=sha(HERE/'seal_manifest.json'),verified_files=len(files),verified_references=len(refs),all_passed=True))
    print('SEALED',len(files),'files;',len(refs),'references;8bench,4UNKNOWN,36diagnostics;goal active')


if __name__=='__main__':main()
