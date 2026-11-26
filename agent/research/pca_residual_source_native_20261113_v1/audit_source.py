"""Source metadata and pure arithmetic;no stock prices or strategy returns."""
import ast
from bs4 import BeautifulSoup
import numpy as np
import pandas as pd
from common import HERE,read,save,sha
from source_reference import source_code,reference
from src.quantlib.neutralization import price_pca_residuals


def main():
    code=source_code();(HERE/'references/source_algorithm.py.txt').write_text(code)
    tree=ast.parse(code);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef))
    init=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='Initialize')
    found={}
    for node in init.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Attribute):
            try:found[node.targets[0].attr]=ast.literal_eval(node.value)
            except (ValueError,TypeError):pass
    assert {k:found[k] for k in ['lookback','num_components','num_equities','rebalance_days']}==dict(lookback=60,num_components=3,num_equities=20,rebalance_days=30)
    method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='GetWeights')
    assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='add_constant' for n in ast.walk(method))
    ondata=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='OnData')
    holding=next(n for n in ast.walk(ondata) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='SetHoldings')
    assert isinstance(holding.args[1],ast.UnaryOp) and isinstance(holding.args[1].op,ast.USub)
    prose=BeautifulSoup((HERE/'references/02 Method.html').read_text(),'html.parser')
    assert 'sm.add_constant' not in '\n'.join(n.get_text() for n in prose.find_all('pre'))
    assert 'Apache License' in (HERE/'references/LICENSE').read_text()
    for r in read(HERE/'source_receipts.json')+[read(HERE/'embedded_receipt.json')]:assert sha(r['path'])==r['sha256']
    rng=np.random.default_rng(425)
    p=pd.DataFrame(np.exp(np.cumsum(rng.normal(0,.02,(60,20)),axis=0)),columns=[f'S{i}' for i in range(20)])
    actual=price_pca_residuals(p);z,residuals,_=reference(p)
    np.testing.assert_allclose(actual.zscores,z,atol=1e-11,rtol=1e-11)
    save(HERE/'source_audit.json',dict(source_constants={k:found[k] for k in ['lookback','num_components','num_equities','rebalance_days']},
        pinned_git_commit=read(HERE/'protocol.json')['source_commit'],embedded_full_code_sha256=sha(HERE/'references/source_algorithm.py.txt'),
        source_full_OLS_has_intercept=True,method_excerpt_omits_intercept=True,
        source_negative_weights_negated_to_long=True,prose_inverse_abs_not_actual_proportional_abs=True,
        synthetic_source_max_z_error=float(np.max(np.abs(actual.zscores-z))),
        formula_arithmetic_matched=True,foreign_account_simulation_run=False,
        git_snippet_license='Apache2.0',embedded_full_code_license='Not inferred from GitHTML iframe;local read-only pure diagnostic reference',
        source_live_backtest_numbers_not_used_as_local_returns=True))
    print('SOURCE_AUDITED60/3/20/30;fullcodeintercept/signverified;pure arithmetic exact within1e-11')


if __name__=='__main__':main()
