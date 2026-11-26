"""Source math and native-input causality, before new economic outcomes."""
import ast
import hashlib
import subprocess
import importlib.util
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,sha,save
from source_reference import source_weights,independent_window
from src.quantlib.portfolio import hierarchical_risk_parity
from backtest.loaders.hrp_inputs import load_hrp_history,hrp_price_window
from backtest.runner import _load_module_from_file, _validate_signal_engine_class


def main():
    assert not(HERE/'runtime/accounts_v1').exists()
    receipts=read(HERE/'source_receipts.json')
    for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
    native=ROOT/'agent/src/quantlib/portfolio.py'
    old=subprocess.check_output(['git','show','HEAD:agent/src/quantlib/portfolio.py'],cwd=ROOT)
    assert hashlib.sha256(old).hexdigest()==sha(native)
    errors=[]
    for n in [2,3,10]:
        for seed in range(4):
            rng=np.random.default_rng(seed);f=pd.DataFrame(rng.normal(0,.01,(252,n)),columns=[f'S{i}'for i in range(n)])
            a=hierarchical_risk_parity(f.cov(),f.corr(),method='single');b=source_weights(f)
            error=float((a-b).abs().max());assert error<1e-12;errors.append(error)
    prepared=read(HERE/'runtime/inputs_recent/prepared.json')['markets']['US']
    price,events=load_hrp_history(prepared['hrp_price_path'],prepared['hrp_price_sha256'],prepared['hrp_event_path'],prepared['hrp_event_sha256'])
    names=sorted(price.columns)[:10];checks=[]
    for day in ['2023-03-31','2024-11-29','2026-08-31']:
        native_window=hrp_price_window(price,events,names,as_of=day)
        independently=independent_window(price,events,names,day)
        pd.testing.assert_frame_equal(native_window,independently,check_exact=True)
        changed=price.copy();changed.loc[changed.index>day]*=7.
        later=events.copy();later.loc[later.index>day]=True
        pd.testing.assert_frame_equal(native_window,hrp_price_window(changed,later,names,as_of=day),check_exact=True)
        pd.testing.assert_frame_equal(native_window,hrp_price_window(price.loc[:day],events.loc[:day],names,as_of=day),check_exact=True)
        checks.append(dict(day=day,observations=len(native_window),native_scalar_and_future_prefix_exact=True))
    ast.parse((HERE/'run_native.py').read_text())
    module=_load_module_from_file(HERE/'signal_engine.py','hrp_preflight_engine')
    _validate_signal_engine_class(module.SignalEngine)
    source_paths=[ROOT/f for f in ['agent/src/quantlib/portfolio.py','agent/backtest/loaders/hrp_inputs.py',
                                 'agent/backtest/engines/base.py','agent/backtest/engines/us_cash_account.py']]
    source_paths+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_metadata.json']
    hashes={str(p):sha(p)for p in source_paths}
    for i,(p,h)in enumerate(hashes.items()):
        target=HERE/'owner_sources'/f'{i:02}_{__import__("pathlib").Path(p).name}';target.parent.mkdir(exist_ok=True)
        target.write_bytes(__import__('pathlib').Path(p).read_bytes())
    save(HERE/'implementation_freeze.json',dict(owner_hashes=hashes,new_financial_outcomes_observed=False))
    save(HERE/'preflight_results.json',dict(native_HRP_unchanged_from_HEAD=True,source_static_method_comparisons=len(errors),max_weight_error=max(errors),input_checks=checks,AST_native_validator_passed=True,new_FA=0,new_accounts=0,new_benches=0))
    print('PREFLIGHT',len(errors),max(errors),checks,flush=True)


if __name__=='__main__':main()
