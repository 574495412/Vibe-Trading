"""Prespecified paired uncertainty on complete native net monthly NAV increments."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap


def monthly(row):
    run=Path(row['run_dir'])
    cfg=read(run/'config.json')
    equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity
    marks=equity.resample('ME').last()
    assert len(marks)==42 and marks.notna().all() and marks.gt(0).all()
    returns=marks/marks.shift(1)-1
    returns.iloc[0]=marks.iloc[0]/cfg['initial_cash']-1
    years=(equity.index[-1]-equity.index[0]).days/365.25
    assert abs(np.prod(1+returns)**(1/years)-1-row['calendar_cagr'])<1e-10
    return returns,years


def spec_pairs(protocol):
    for candidate,control in protocol['economic_gate']['candidate_pairs'].items():
        yield candidate,control
        yield candidate,'benchmark'


def main():
    account=HERE/'runtime/accounts_v2/verified.json'
    comparison=HERE/'batch_comparison.json'
    verified=read(account)
    assert verified['actual_benches']==24 and verified['all_complete']
    rows=verified['accounts']
    protocol=read(HERE/'protocol.json')
    spec=protocol['uncertainty']
    contract=read(HERE/'uncertainty_contract.json')
    assert contract['primary_claim_scenario']=='zero'
    has_differences=any(r['changed_files'] for r in read(comparison)['claim_comparisons'])
    claims=['zero','gross'] if has_differences else ['zero']
    out=HERE/'runtime/uncertainty_v1'
    out.mkdir(parents=True,exist_ok=False)
    results=[]
    series={}
    hashes={str(p):sha(p) for p in (HERE/'protocol.json', account, comparison, HERE/'uncertainty_contract.json',
        ROOT/'agent/backtest/validation.py', ROOT/'agent/backtest/paired_validation.py')}
    index={(r['policy'],r['cost'],r['claim']):r for r in rows}
    for claim in claims:
        for cost in protocol['costs']:
            for candidate,control in spec_pairs(protocol):
                a,b=[index[(p,cost,claim)] for p in (candidate,control)]
                ar,years=monthly(a)
                br,byears=monthly(b)
                assert years==byears and ar.index.equals(br.index)
                for name,row,r in [(candidate,a,ar),(control,b,br)]:
                    series[f'{name}_{cost}_{claim}']=r
                    p=Path(row['run_dir'])/'artifacts/equity.csv'
                    hashes[str(p)]=sha(p)
                for block in [spec['block_months_main'],*spec['sensitivity_blocks']]:
                    result=paired_block_bootstrap(ar,br,block_length=block,n_bootstrap=spec['repetitions'],
                        annualization=len(ar)/years,confidence=.95,seed=spec['seed'],family_sizes=(1,spec['local_comparisons']))
                    assert abs(result['cagr_spread']-(a['calendar_cagr']-b['calendar_cagr']))<1e-10
                    results.append(dict(cost=cost,candidate=candidate,control=control,claim=claim,
                                        primary=claim=='zero' and block==spec['block_months_main'],result=result))
    pd.DataFrame(series).to_csv(out/'monthly_native_returns.csv')
    primary=[r for r in results if r['primary']]
    assert len(primary)==spec['local_comparisons']==8
    passes=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==8) for r in primary)
    save(HERE/'uncertainty.json',dict(results=results,primary_local_family_gate=passes,primary_comparisons=8,
         evaluated_claims=claims,gross_evaluation_is_sensitivity=True,gross_and_zero_independent_trials=False,
         historical_complete_search_corrected=False,independent_oos=False,source_hashes=hashes,
         monthly_returns=str(out/'monthly_native_returns.csv'),monthly_returns_sha256=sha(out/'monthly_native_returns.csv'),prespecified=True))
    print('PAIRED_UNCERTAINTY',len(results),'interval sets; 8 primary comparisons',flush=True)


if __name__=='__main__':
    main()
