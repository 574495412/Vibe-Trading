"""Compare old98 actual core computations with the default-empty extension."""
from pathlib import Path
import hashlib,importlib.util,json,sys
import pandas as pd
from src.factors.registry import Registry

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module);return module
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'registry_default_parity.json').exists()
    old=load('registry_before_nullable',HERE/'owner_before/registry.py').Registry(zoo_root=ROOT/'agent/src/factors/zoo')
    new=Registry();names=old.list(zoo='core')
    assert len(names)==98 and set(new.list(zoo='core'))-set(names)=={'core_sales_growth_overhead_growth'}
    fixture=load('native_core_contract_fixture',ROOT/'agent/tests/factors/test_core_registry.py');daily,weekly=fixture.core_panels.__wrapped__()
    checks=[]
    for name in names:
        panel=fixture._panel_for_factor(name,daily,weekly);left=old.compute(name,panel);right=new.compute(name,panel)
        pd.testing.assert_frame_equal(left,right,check_exact=True)
        assert new.get(name).meta['nullable_columns']==[]
        checks.append(dict(factor_id=name,cells=left.size,finite_cells=int(left.notna().sum().sum()),default_nullable_empty=True,computed_values_exact=True))
    out=dict(previous_core_factors_checked=98,new_core_count=99,values_cells_compared=sum(x['cells']for x in checks),checks=checks,
        old_registry_sha256=sha(HERE/'owner_before/registry.py'),new_registry_sha256=sha(ROOT/'agent/src/factors/registry.py'),
        scope='Actual Registry computations on existing core synthetic contracts;not funded accounts or all other zoo inputs',new_accounts=0,new_benches=0)
    (HERE/'registry_default_parity.json').write_text(json.dumps(out,indent=2)+'\n');print('OLD98_REGISTRY_DEFAULT_PARITY',out['values_cells_compared'],flush=True)

if __name__=='__main__':main()
