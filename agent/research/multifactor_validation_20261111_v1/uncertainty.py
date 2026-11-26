"""Native paired block uncertainty on complete already-observed NAV paths."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap


def monthly(row):
    run=Path(row['run_dir']);cfg=read(run/'config.json')
    equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity
    marks=equity.resample('ME').last()
    assert len(marks)==42 and marks.notna().all() and (marks>0).all() and cfg['initial_cash']==10000
    returns=marks/marks.shift(1)-1
    returns.iloc[0]=marks.iloc[0]/cfg['initial_cash']-1
    years=(equity.index[-1]-equity.index[0]).days/365.25
    point=np.prod(1+returns)**(1/years)-1
    assert abs(point-row['calendar_cagr'])<1e-12
    return returns,years,{'path':str(run/'artifacts/equity.csv'),'sha256':sha(run/'artifacts/equity.csv')}


def main():
    protocol=read(HERE/'protocol.json');spec=protocol['uncertainty']
    ref_path=HERE.parent/'acceleration_filing_revalidation_20261111_v1/results.json'
    ref=read(ref_path);bench=read(HERE/'results.json')
    out=HERE/'runtime/uncertainty_v1';out.mkdir(parents=True,exist_ok=False)
    manifest={str(ref_path):sha(ref_path),str(HERE/'results.json'):sha(HERE/'results.json'),str(HERE/'protocol.json'):sha(HERE/'protocol.json'),
              str(ROOT/'agent/backtest/validation.py'):sha(ROOT/'agent/backtest/validation.py'),str(ROOT/'agent/backtest/paired_validation.py'):sha(ROOT/'agent/backtest/paired_validation.py')}
    series={};results=[]
    for cost in spec['costs']:
        candidate=next(r for r in ref['accounts'] if r['policy']=='combined' and r['cost']==cost and r['claim']=='zero')
        candidate_returns,years,source=monthly(candidate);manifest[source['path']]=source['sha256']
        gross=next(r for r in ref['accounts'] if r['policy']=='combined' and r['cost']==cost and r['claim']=='gross')
        pd.testing.assert_series_equal(candidate_returns,monthly(gross)[0])
        series['candidate_'+cost]=candidate_returns
        for name in spec['primary_comparisons']:
            owner=ref if name=='SPY' else bench
            policy='benchmark' if name=='SPY' else name
            row=next(r for r in owner['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='zero')
            returns,other_years,source=monthly(row)
            assert other_years==years and returns.index.equals(candidate_returns.index)
            gross=next(r for r in owner['accounts'] if r['policy']==policy and r['cost']==cost and r['claim']=='gross')
            pd.testing.assert_series_equal(returns,monthly(gross)[0])
            manifest[source['path']]=source['sha256'];series[name+'_'+cost]=returns
            for block in [spec['primary_block_months'],*spec['sensitivity_block_months']]:
                r=paired_block_bootstrap(candidate_returns,returns,block_length=block,n_bootstrap=spec['n_bootstrap'],annualization=len(returns)/years,
                    confidence=spec['confidence'],seed=spec['seed'],family_sizes=(1,spec['primary_family_size'],*spec['family_sensitivity']))
                assert abs(r['cagr_spread']-(candidate['calendar_cagr']-row['calendar_cagr']))<1e-12
                results.append({'cost':cost,'benchmark':name,'primary':block==spec['primary_block_months'],'result':r})
                print('BOOTSTRAPPED',cost,name,'block',block,'primary family lower',next(x['cagr_spread_lower'] for x in r['intervals'] if x['family_size']==8),flush=True)
    pd.DataFrame(series).to_csv(out/'monthly_native_returns.csv')
    primary=[r for r in results if r['primary']]
    gate=all(next(x['positive_lower_bound'] for x in r['result']['intervals'] if x['family_size']==spec['primary_family_size']) for r in primary)
    payload={'protocol_sha256':sha(HERE/'protocol.json'),'results':results,'primary_family_gate':gate,'primary_comparisons':len(primary),
             'historical_search_corrected':False,'prior_trial_count_status':'UNKNOWN_COMPLETE_SEARCH; family80/800 are prespecified sensitivities, not estimated effective trial counts',
             'independent_oos':False,'source_and_owner_hashes':manifest,'monthly_returns':str(out/'monthly_native_returns.csv'),
             'monthly_returns_sha256':sha(out/'monthly_native_returns.csv'),'orders_submitted':0,'broader_goal_complete':False}
    save(HERE/'uncertainty.json',payload);save(out/'uncertainty.json',payload)
    print('PRIMARY_FAMILY_GATE',gate,flush=True)


if __name__=='__main__':main()
