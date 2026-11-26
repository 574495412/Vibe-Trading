"""Seal complete actual native execution-factorial evidence."""
from pathlib import Path
import hashlib,sqlite3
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
        for path,h in mapping.items():assert digest(path)==h,path;refs[path]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');v=read(HERE/'verification_summary.json')
    assert r['native_attempts']==r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==16
    assert not r['failed_unknown_accounts'] and len(r['baseline_parity'])==4
    assert not any(r['candidate_execution_gate'].values()) and len(r['comparisons'])==12
    assert v['retry_fills_individually_verified']==1170 and v['retry_open_state_checks']==953
    add({x['path']:x['sha256'] for x in p['inputs'].values()})
    for cohort in ['early','later']:
        prepared=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json');add(prepared['source_and_input_hashes'])
        add(prepared['markets']['US']['input_hashes'])
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==11
        assert read(folder/'completion.json')['attempts']==read(folder/'completion.json')['tool_success']==8
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        for a in read(folder/'accounts.json'):
            run=Path(a['run_dir']);assert read(run/'state.json')['status']=='success'
            assert len(read(run/'bench_readback.json'))==1 and read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',ROOT/'agent/tests/test_cash_rebalance_retry.py',ROOT/'agent/tests/test_holdings_rebalance_selector.py']:refs[str(f)]=digest(f)
    assert '24 passed' in (HERE/'native_tests.log').read_text()
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,files=files,immutable_references=refs,
        native_attempts=16,actual_successful_native_accounts=16,actual_initial_bench_rows=16,failed_unknown_accounts=0,exact_baseline_replicas=4,factorial_arms=4,new_execution_candidates=3,new_alpha_candidates=0,
        targeted_native_tests_passed=24,disabled_isolated_clones=22,new_factor_diagnostics=0,reused_phase_native_factor_receipts=120,
        retry_fills_individually_verified=1170,retry_open_state_checks=953,all_terminal_books_flat=True,candidate_execution_gate=r['candidate_execution_gate'],
        new_market_requests=0,new_dividend_requests=0,new_event_requests=0,source_captures=1,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;16 actual native benches;1170 retry fills;all3 variants rejected;goal incomplete')

if __name__=='__main__':main()
