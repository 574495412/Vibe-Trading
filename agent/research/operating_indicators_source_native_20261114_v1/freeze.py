"""Pin corrected native inputs/Registry/FA owners before feature results."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,shutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'implementation_freeze.json').exists()
    assert '42 passed'in(HERE/'tests_final.log').read_text()
    parity=read(HERE/'registry_default_parity.json');assert parity['previous_core_factors_checked']==98 and parity['values_cells_compared']==792000
    paths=[ROOT/f for f in ['agent/backtest/loaders/annual_operating_inputs.py','agent/backtest/loaders/annual_operating_inputs.md','agent/backtest/loaders/annual_filing_inputs.py','agent/backtest/loaders/sec_quarterly_revenue.py','agent/src/factors/zoo/core/sales_growth_overhead_growth.py','agent/src/factors/registry.py','agent/src/factors/nullable_financial_dependencies.md','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py','agent/tests/test_annual_operating_inputs.py','agent/tests/factors/test_nullable_financial_dependencies.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    paths+=list(HERE.glob('*.py'))+[HERE/n for n in ['research_protocol.json','admission_protocol.json','backlog_admission.json','registry_default_parity.json','source_receipts.json','tests_final.log']]
    deps=read(HERE/'input_dependencies.json');protocol=read(HERE/'research_protocol.json')
    for key in ['baseline','labels','issuer_plan','peer_catalog']:
        path=protocol['inputs'][key];deps[path]=sha(path)
    for r in read(HERE/'source_receipts.json'):deps[r['path']]=r['sha256']
    for path,h in deps.items():assert sha(path)==h,path
    hashes={str(p):sha(p)for p in paths}
    output=dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,input_hashes=deps,before_new_financial_snapshots_features_FA_and_accounts=True,
        initial_preflight_failures_preserved='3failed30passed:Registry maskednullable24month fallback;unknowncell/axisassertions corrected;all before real new features')
    (HERE/'implementation_freeze.json').write_text(json.dumps(output,indent=2)+'\n')
    for p in paths:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    print('NATIVE_OPERATING_OWNERS_FROZEN',len(hashes),len(deps),flush=True)

if __name__=='__main__':main()
