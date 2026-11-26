"""Pin Kelly finite-source branch and native integration before new accounts."""
import ast
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
from source_reference import independent_window,source_qp,source_weights
from src.quantlib.portfolio import expanding_log_moments,long_only_log_growth
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.online_allocation_inputs import expanding_log_history
from backtest.runner import _load_module_from_file,_validate_signal_engine_class


def main():
    assert not(HERE/'runtime/accounts_v1').exists()and not(HERE/'implementation_freeze.json').exists()
    assert '80 passed'in(HERE/'tests_preflight.log').read_text()
    receipts=read(HERE/'source_receipts.json');assert len(receipts)==6
    for row in receipts:assert sha(row['path'])==row['sha256']
    docs=read(HERE/'native_document_readback.json');assert len(docs)==10 and all(d['status']=='ok'and not d['truncated']for d in docs)
    previous=HERE.parent/'eg_allocation_native_20261116_v1';oldmanifest=read(previous/'evidence_manifest.json');cache={}
    for path,d in oldmanifest['files'].items():
        st=Path(path).stat();key=(st.st_dev,st.st_ino)
        if key not in cache:cache[key]=sha(path)
        assert cache[key]==d,path
    unchanged=[]
    oldowners=read(previous/'implementation_freeze.json')['owner_hashes']
    for relative in ['agent/src/quantlib/portfolio.py','agent/src/quantlib/online_allocation.py','agent/backtest/loaders/online_allocation_inputs.py']:
        current=ROOT/relative
        if str(current)in oldowners:
            archived=[f for f in(previous/'owner_sources').iterdir()if f.name.split('_',1)[-1]==current.name]
        else:
            archived=[previous/'runtime/accounts_v1/owner_sources'/relative]
        assert len(archived)==1 and archived[0].exists()
        before={n.name:ast.dump(n)for n in ast.parse(archived[0].read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
        after={n.name:ast.dump(n)for n in ast.parse(current.read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
        assert all(after[name]==body for name,body in before.items());unchanged.append(relative)
    errors=[]
    for n in [2,3,6]:
        for seed in range(4):
            rng=np.random.default_rng(seed);a=rng.normal(0,.01,(n,n));c=a.T@a+np.eye(n)*.0001
            labels=[f'S{i}'for i in range(n)];cov=pd.DataFrame(c,index=labels,columns=labels);mu=pd.Series(rng.normal(.0005,.001,n),index=labels)
            native,_=long_only_log_growth(mu,cov);reference=source_qp(mu,cov)
            error=float((native-reference).abs().max());assert error<1e-8;errors.append(error)
    prep=read(HERE/'runtime/inputs_recent/prepared.json');assert prep['protocol_sha256']==sha(HERE/'protocol.json')
    for path,d in prep['source_and_input_hashes'].items():assert sha(path)==d,path
    us=prep['markets']['US'];price,events=load_hrp_history(us['hrp_price_path'],us['hrp_price_sha256'],us['hrp_event_path'],us['hrp_event_sha256'])
    names=sorted(price.columns)[:10];checks=[]
    for day in ['2023-03-31','2024-11-29','2026-08-31']:
        actual=expanding_log_history(price,events,names,as_of=day);reference=independent_window(price,events,names,day)
        pd.testing.assert_frame_equal(actual,reference,check_exact=False,atol=1e-15,rtol=1e-13)
        changed=price.copy();changed.loc[changed.index>day]*=17;later=events.copy();later.loc[later.index>day]=True
        pd.testing.assert_frame_equal(actual,expanding_log_history(changed,later,names,as_of=day),check_exact=True)
        pd.testing.assert_frame_equal(actual,expanding_log_history(price.loc[:day],events.loc[:day],names,as_of=day),check_exact=True)
        mu,cov=expanding_log_moments(actual);w,_=long_only_log_growth(mu,cov);independent=source_weights(reference)
        error=float((w-independent).abs().max());assert error<1e-8
        checks.append(dict(decision=day,history_rows=len(actual),minimum_observed_count=int(actual.count().min()),source_weight_error=error,actual_future_perturbation_and_truncation_exact=True))
    for path in HERE.glob('*.py'):ast.parse(path.read_text())
    module=_load_module_from_file(HERE/'signal_engine.py','kelly_preflight');_validate_signal_engine_class(module.SignalEngine)
    files=[ROOT/name for name in ['agent/src/quantlib/portfolio.py','agent/src/quantlib/online_allocation.py','agent/backtest/loaders/online_allocation_inputs.py','agent/backtest/loaders/hrp_inputs.py','agent/backtest/engines/base.py','agent/backtest/engines/us_cash_account.py','agent/tests/test_kelly_allocation.py','agent/tests/quantlib/test_frontier.py','agent/src/skills/strategy-dev-manager/SKILL.md']]
    files+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'source_metadata.json']
    for i,path in enumerate(files):
        dest=HERE/'owner_sources'/f'{i:02}_{path.name}';dest.parent.mkdir(exist_ok=True);dest.write_bytes(path.read_bytes())
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes={str(p):sha(p)for p in files},new_financial_outcomes_observed=False,source_paper_fulltext_unread=True,old_callable_AST_unchanged=unchanged,prior_EG_internal_files_exact=len(oldmanifest['files'])))
    save(HERE/'test_receipt.json',dict(passed=80,log_sha256=sha(HERE/'tests_preflight.log'),source_hashes={str(p):sha(p)for p in files[:9]},before_actual_accounts=True))
    save(HERE/'preflight_results.json',dict(source_QP_comparisons=len(errors),max_weight_error=max(errors),native_DocReader_source_calls=len(docs),input_checks=checks,AST_native_validator_passed=True,old_callable_AST_unchanged=unchanged,new_FA=0,new_accounts=0,new_benches=0))
    print('PREFLIGHT_KELLY',len(errors),max(errors),checks,flush=True)


if __name__=='__main__':main()
