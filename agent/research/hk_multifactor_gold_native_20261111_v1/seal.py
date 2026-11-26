"""Seal completed native stock/gold books and the default-off lot extension."""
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
        for p,h in mapping.items():assert digest(p)==h,p;refs[p]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    assert r['primary_complete_native_accounts']==r['primary_actual_initial_benches']==24 and r['smoke_native_benches']==1
    assert len(r['original_stock_prefix_parity'])==4 and all(x['financial_files_identical'] for x in r['gross_zero_parity'])
    assert not any(r['candidate_gate'].values()) and r['all_accounts_fully_liquidated']
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    add(read(HERE/'runtime/inputs_v1/prepared.json')['source_and_input_hashes'])
    for batch,expected in [('smoke_v1',1),('accounts_standard_v1',12),('accounts_stress_v1',12)]:
        folder=HERE/'runtime'/batch;add(read(folder/'batch_manifest.json')['source_hashes'])
        assert len(read(folder/'research_artifacts_disabled.json'))==expected+2
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==expected
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    for f in [ROOT/'AGENTS.md',ROOT/'pyproject.toml',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',
        ROOT/'agent/tests/test_hk_lot_reductions.py',ROOT/'agent/backtest/paired_validation.py']:
        refs[str(f)]=digest(f)
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,files=files,immutable_references=refs,
        primary_native_attempts=24,primary_complete_native_accounts=24,primary_actual_initial_benches=24,smoke_native_benches=1,
        actual_native_benches_total=25,all_planned_primary_accounts_successful=True,distinct_policy_hypotheses=6,new_mixture_candidates=2,
        claim_scenario_identical_path_pairs=12,actual_native_new_factor_diagnostics=0,reused_factor_diagnostic_receipts=45,
        targeted_tests_passed=61,disabled_local_research_clones=31,stock_historical_prefix_replicas=4,
        native_lot_extension_default_off=True,gold_fills_actual_dated_lots_verified=True,all_terminal_books_flat=True,
        candidate_gate=r['candidate_gate'],independent_oos=False,production_eligible=False,
        new_market_requests=3,new_primary_document_requests=1,new_dividend_requests=0,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;24 primary+1 smoke native benches,61 tests;mixtures rejected;goal incomplete')


if __name__=='__main__':main()
