"""Prespecified paired uncertainty on complete native net monthly NAV increments."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from backtest.validation import paired_block_bootstrap


def monthly(row):
    run=Path(row['run_dir']);cfg=read(run/'config.json');equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True,float_precision='round_trip').equity;marks=equity.resample('ME').last();assert len(marks)==69 and marks.notna().all() and marks.gt(0).all();returns=marks/marks.shift(1)-1;returns.iloc[0]=marks.iloc[0]/cfg['initial_cash']-1;years=(equity.index[-1]-equity.index[0]).days/365.25;assert abs(np.prod(1+returns)**(1/years)-1-row['calendar_cagr'])<1e-10;return returns,years


def main():
    verified=read(HERE/'runtime/accounts_v1/verified.json');assert verified['actual_benches']==16 and verified['all_complete'];rows=verified['accounts'];protocol=read(HERE/'runtime/inputs_v1/protocol.json');spec=read(HERE/'protocol.json')['uncertainty'];out=HERE/'runtime/uncertainty_v2';out.mkdir(parents=True,exist_ok=False);results=[];series={};hashes={str(HERE/'protocol.json'):sha(HERE/'protocol.json'),str(HERE/'runtime/accounts_v1/verified.json'):sha(HERE/'runtime/accounts_v1/verified.json'),str(ROOT/'agent/backtest/validation.py'):sha(ROOT/'agent/backtest/validation.py'),str(ROOT/'agent/backtest/paired_validation.py'):sha(ROOT/'agent/backtest/paired_validation.py')}
    for cost in protocol['costs']:
        for candidate,control in spec_pairs(protocol):
            a=next(r for r in rows if r['policy']==candidate and r['cost']==cost and r['claim']=='zero');b=next(r for r in rows if r['policy']==control and r['cost']==cost and r['claim']=='zero');ar,years=monthly(a);br,byears=monthly(b);assert years==byears and ar.index.equals(br.index)
            for name,row,r in [(candidate,a,ar),(control,b,br)]:
                series[name+'_'+cost]=r;p=Path(row['run_dir'])/'artifacts/equity.csv';hashes[str(p)]=sha(p)
            for block in [spec['block_months_main'],*spec['sensitivity_blocks']]:
                result=paired_block_bootstrap(ar,br,block_length=block,n_bootstrap=spec['repetitions'],annualization=len(ar)/years,confidence=.95,seed=spec['seed'],family_sizes=(1,spec['local_comparisons']))
                assert abs(result['cagr_spread']-(a['calendar_cagr']-b['calendar_cagr']))<1e-10
                results.append(dict(cost=cost,candidate=candidate,control=control,primary=block==spec['block_months_main'],result=result))
    pd.DataFrame(series).to_csv(out/'monthly_native_returns.csv');primary=[r for r in results if r['primary']];assert len(primary)==8
    save(HERE/'uncertainty.json',dict(results=results,primary_local_family_gate=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==8) for r in primary),historical_complete_search_corrected=False,independent_oos=False,source_hashes=hashes,monthly_returns=str(out/'monthly_native_returns.csv'),monthly_returns_sha256=sha(out/'monthly_native_returns.csv'),prespecified=True))
    print('PAIRED_UNCERTAINTY',len(results),'comparisons',flush=True)


def spec_pairs(protocol):
    for candidate,control in {'momentum_roa':'momentum','momentum_roa_investment':'momentum'}.items():
        yield candidate,control
        yield candidate,'benchmark'

if __name__=='__main__':main()
