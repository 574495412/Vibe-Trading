"""Seal actual native accounts, retained audit repair and default-off extension."""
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
    def add(mapping,batch=None):
        for name,h in mapping.items():
            f=Path(name)
            if digest(f)!=h:
                assert batch is not None
                archive=batch/'owner_sources'/f.relative_to(ROOT)
                assert digest(archive)==h,(name,'unexplained source drift')
                f=archive
            refs[str(f)]=h
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    assert r['primary_complete_native_accounts']==r['primary_actual_initial_benches']==24
    assert len(r['default_off_parent_full_path_parity'])==12 and len(r['gross_zero_parity'])==12
    assert r['entry_open_equity_checks']==7992 and r['all_accounts_fully_liquidated']
    add({v['path']:v['sha256'] for v in p['inputs'].values()})
    add(read(HERE/'runtime/inputs_v1/prepared.json')['source_and_input_hashes'])
    for name,n in [('smoke_v1',1),('accounts_v1',24)]:
        batch=HERE/'runtime'/name;add(read(batch/'batch_manifest.json')['source_hashes'],batch)
        assert len(read(batch/'research_artifacts_disabled.json'))==n+2
        with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==n
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        audits=read(batch/'per_account_audits.json');assert len(audits)==n and all(a['complete'] for a in audits)
    for f in [ROOT/'AGENTS.md',ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md',ROOT/'agent/tests/test_entry_feasibility.py',ROOT/'agent/tests/test_hk_lot_reductions.py',ROOT/'agent/tests/test_hk_partial_capacity_suspension.py']:refs[str(f)]=digest(f)
    save(HERE/'validation.json',dict(command='.venv/bin/python -m pytest agent/tests/test_entry_feasibility.py agent/tests/test_hk_lot_reductions.py agent/tests/test_hk_partial_capacity_suspension.py -q',observed_passed=40,observed_seconds=.63,primary_complete_native_accounts=24,actual_native_benches_total=25,default_off_full_financial_path_controls=12,entry_open_equity_checks=7992,disabled_isolated_clones=29,audit_repair_preserved=True,new_market_requests=0,new_dividend_requests=0))
    files={str(f.relative_to(HERE)):digest(f) for f in sorted(HERE.rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name!='completion.json'}
    save(HERE/'completion.json',dict(checkpoint_complete=True,broader_goal_complete=False,production_eligible=False,independent_oos=False,files=files,immutable_references=refs,primary_complete_native_accounts=24,primary_actual_initial_benches=24,smoke_native_benches=1,actual_native_benches_total=25,targeted_tests_passed=40,disabled_local_research_clones=29,candidate_gate=r['candidate_gate'],mixture_vs_feasible_stock_gate=r['mixture_vs_feasible_stock_gate'],new_market_requests=0,new_dividend_requests=0,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files,',len(refs),'refs;24 primary+1 smoke actual native benches;goal incomplete')

if __name__=='__main__':main()
