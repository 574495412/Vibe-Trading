"""Freeze source/math/clock integration before actual new account outcomes."""
import ast
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
from source_reference import source_weights,independent_window,independent_reference
from src.quantlib.online_allocation import moving_average_reversion
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.online_allocation_inputs import moving_average_window,funded_reference_weights
from backtest.runner import _load_module_from_file,_validate_signal_engine_class


def main():
    assert not(HERE/'runtime/accounts_v1').exists()and not(HERE/'implementation_freeze.json').exists()
    assert '25 passed'in(HERE/'tests_preflight.log').read_text()
    receipts=read(HERE/'source_receipts.json');assert len(receipts)==6
    for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
    paper=read(HERE/'paper_source_receipt.json');assert paper['status']==200 and sha(paper['path'])==paper['sha256']
    pages=read(HERE/'paper_native_readback.json');assert len(pages)==8 and all(r['status']=='ok'and not r['truncated']for r in pages)
    assert all(r['status']=='ok'and not r['truncated']for r in read(HERE/'native_document_readback.json'))
    assert read(HERE/'held_b_native_readback.json')['status']=='ok'
    errors=[]
    for n in [2,3,10]:
        for seed in range(4):
            rng=np.random.default_rng(seed);p=pd.DataFrame(np.exp(rng.normal(0,.03,(5,n)))*100,columns=[f'S{i}'for i in range(n)])
            b=pd.Series(rng.dirichlet(np.ones(n)),index=p.columns)
            for epsilon in [1.001,10.]:
                native,_=moving_average_reversion(p,b,epsilon=epsilon);reference=source_weights(p,b,epsilon)
                error=float((native-reference).abs().max());assert error<1e-10;errors.append(error)
    prep=read(HERE/'runtime/inputs_recent/prepared.json');assert sha(HERE/'protocol.json')==prep['protocol_sha256']
    for p,d in prep['source_and_input_hashes'].items():assert sha(p)==d,p
    us=prep['markets']['US'];price,events=load_hrp_history(us['hrp_price_path'],us['hrp_price_sha256'],us['hrp_event_path'],us['hrp_event_sha256'])
    names=sorted(price.columns)[:10];checks=[]
    for day in ['2023-03-31','2024-11-29','2026-08-31']:
        window=moving_average_window(price,events,names,as_of=day)
        pd.testing.assert_frame_equal(window,independent_window(price,events,names,day),check_exact=True)
        changed=price.copy();changed.loc[changed.index>day]*=17
        later=events.copy();later.loc[later.index>day]=True
        pd.testing.assert_frame_equal(window,moving_average_window(changed,later,names,as_of=day),check_exact=True)
        pd.testing.assert_frame_equal(window,moving_average_window(price.loc[:day],events.loc[:day],names,as_of=day),check_exact=True)
        held={s:float(i)for i,s in enumerate(names)};opens={s:float(price.at[pd.Timestamp(day),s])for s in names}
        b=funded_reference_weights(names,{s:dict(size=q)for s,q in held.items()},opens)
        reference=independent_reference(names,held,opens)
        np.testing.assert_allclose(b,reference,atol=1e-14,rtol=0)
        checks.append(dict(decision=day,prices=len(window),source_scalar_future_and_truncation_exact=True))
    for name in ['signal_engine.py','run_native.py','evaluate.py','target_audit.py']:ast.parse((HERE/name).read_text())
    module=_load_module_from_file(HERE/'signal_engine.py','olmar_preflight_engine');_validate_signal_engine_class(module.SignalEngine)
    files=[ROOT/p for p in ['agent/src/quantlib/online_allocation.py','agent/src/quantlib/online_allocation.md',
        'agent/backtest/loaders/online_allocation_inputs.py','agent/backtest/loaders/hrp_inputs.py',
        'agent/backtest/engines/base.py','agent/backtest/engines/us_cash_account.py',
        'agent/tests/quantlib/test_online_allocation.py','agent/tests/test_online_allocation_inputs.py',
        'agent/src/skills/strategy-dev-manager/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','source_metadata.json']]
    hashes={str(p):sha(p)for p in files}
    for i,p in enumerate(files):
        target=HERE/'owner_sources'/f'{i:02}_{p.name}';target.parent.mkdir(exist_ok=True);target.write_bytes(p.read_bytes())
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        owner_hashes=hashes,new_financial_outcomes_observed=False,source_paper_and_code_read_before_accounts=True))
    save(HERE/'test_receipt.json',dict(passed=25,log_sha256=sha(HERE/'tests_preflight.log'),
        source_hashes={str(p):sha(p)for p in files[:9]},before_actual_accounts=True))
    save(HERE/'preflight_results.json',dict(source_math_comparisons=len(errors),max_weight_error=max(errors),
        actual_paper_pages_read=8,native_DocReader_source_calls=len(read(HERE/'native_document_readback.json'))+1,
        input_checks=checks,AST_native_validator_passed=True,new_FA=0,new_accounts=0,new_benches=0))
    print('PREFLIGHT_OLMAR',len(errors),max(errors),checks,flush=True)


if __name__=='__main__':main()
