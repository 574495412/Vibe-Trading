"""Freeze the new native source/inputs/Registry/FA before real exposures."""
from datetime import datetime,timezone
from pathlib import Path
import json,hashlib,shutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    assert not(HERE/'runtime').exists() and not(HERE/'implementation_freeze.json').exists()
    assert '63 passed'in(HERE/'tests_final.log').read_text()
    p=read(HERE/'research_protocol.json');deps=read(HERE/'input_dependencies.json')
    for key in ['baseline','labels','issuer_plan','peer_catalog']:
        f=p['inputs'][key];deps[f]=sha(f)
    for item in read(HERE/'source_receipts.json'):deps[item['path']]=item['sha256']
    for f in (HERE/'references').iterdir():deps[str(f)]=sha(f)
    source=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    for f in [source/'price.csv',source/'nonordinary.csv',HERE.parent/'dollar_volume_source_native_20261115_v1/protocol.json']:
        deps[str(f)]=sha(f)
    for f,digest in deps.items():assert sha(f)==digest,f
    owners=[ROOT/f for f in ['agent/backtest/loaders/annual_sales_inventory.py','agent/backtest/loaders/annual_sales_inventory.md',
        'agent/backtest/loaders/annual_operating_inputs.py','agent/backtest/loaders/annual_filing_inputs.py',
        'agent/backtest/loaders/sec_quarterly_revenue.py','agent/src/factors/zoo/core/sales_growth_inventory_growth.py',
        'agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/tests/test_annual_sales_inventory.py','agent/tests/factors/test_core_registry.py','agent/src/skills/factor-research/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/n for n in ['research_protocol.json','source_admission.json','source_receipts.json','tests_final.log']]
    frozen=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_snapshots_scores_or_outcomes=True,
        owner_hashes={str(f):sha(f)for f in owners},input_hashes=deps,source_implementation_not_imported=True,
        preflight_failures='2failed61passed:all-core synthetic fixture initially lacked the new factor inputs;corrected before real features;final63pass')
    (HERE/'implementation_freeze.json').write_text(json.dumps(frozen,indent=2)+'\n')
    dest=HERE/'owner_sources';dest.mkdir()
    for f in owners:shutil.copyfile(f,dest/(sha(f)+'_'+f.name))
    print('FROZEN_SALES_INVENTORY_NATIVE',len(owners),len(deps),flush=True)
if __name__=='__main__':main()
