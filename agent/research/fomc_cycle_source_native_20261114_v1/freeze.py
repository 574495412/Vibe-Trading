"""Pin source/native owners and original quote contracts before cycle states."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,shutil
import yaml
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'implementation_freeze.json').exists()
    paths=[ROOT/p for p in ['agent/src/quantlib/fomc_cycle.py','agent/src/quantlib/fomc_cycle.md','agent/tests/test_fomc_cycle.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/loaders/local_loader.py','agent/backtest/runner.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/src/tools/doc_reader_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    paths+=list(HERE.glob('*.py'))+[HERE/n for n in ['source_pin.json','protocol.json','test_receipt.json','tests_final.log','test_collection.log','native_paper_chunks.json','source_receipts.json','github_source_receipts.json']]
    deps={r['path']:r['sha256']for r in read(HERE/'source_receipts.json')+read(HERE/'github_source_receipts.json')}
    facts=HERE.parent/'macro_news_native_20261112_v1/runtime/fed_rate_facts.csv';deps[str(facts)]=sha(facts)
    for ref in read(HERE/'protocol.json')['baseline_references']:
        old=Path(ref['run_dir'])
        for p in [old/'config.json',old/'data_bridge.yaml',old/'code/signal_engine.py']:deps[str(p)]=sha(p)
        for row in yaml.safe_load((old/'data_bridge.yaml').read_text())['sources']:deps[row['path']]=sha(row['path'])
        for p in (old/'artifacts').iterdir():
            if p.is_file()and not p.name.startswith('ohlcv_'):deps[str(p)]=sha(p)
    hashes={str(p):sha(p)for p in paths}
    for p,h in deps.items():assert sha(p)==h,p
    output=dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=deps,before_new_cycle_states_and_accounts=True)
    (HERE/'implementation_freeze.json').write_text(json.dumps(output,indent=2)+'\n')
    for p in paths:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    print('NATIVE_OWNERS_INPUTS_FROZEN',len(hashes),len(deps),flush=True)

if __name__=='__main__':main()
