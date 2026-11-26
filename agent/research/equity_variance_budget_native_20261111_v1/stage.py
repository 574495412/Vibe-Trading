"""Admit ETF risk inputs and stage the three previously executed account contracts."""
import argparse
from pathlib import Path
import statistics
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE,ROOT,read,save,sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.loaders.monthly_volatility_inputs import session_returns
from src.quantlib.volatility_budget import monthly_variance_budget,prewindow_constant


def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def source_inputs(paths,market):
    if market=='US':
        etf=panel(paths['source_us_spy']).loc['2017-01-01':,'total_return'].to_frame('SPY.US')
        daily,_=session_returns(etf,market='XNYS')
        return daily['SPY.US'],[]
    etf=panel(paths['source_hk_cash_reinvestment'])[['2800.HK']]
    segments=panel(paths['source_hk_segments'])[['2800.HK']]
    closures=read(paths['source_hk_closures'])
    for row in closures.values():
        assert row['trading_closed'] and sha(row['path'])==row['sha256']
    daily,_=session_returns(etf,market='XHKG',segments=segments,verified_closures=list(closures))
    return daily['2800.HK'],[row['path'] for row in closures.values()]


def scalar_check(daily,model):
    periods=daily.index.to_period('M')
    variance={}
    maximum=0.
    known=0
    for month,row in model.iterrows():
        group=daily.loc[periods==month].tolist()
        if len(group)>=15 and all(np.isfinite(group)):
            variance[month]=statistics.variance(group)
        if month in variance and variance[month]>0:
            maximum=max(maximum,abs(row.variance-variance[month]))
        else:
            assert pd.isna(row.variance)
        previous=[variance.get(month-lag) for lag in range(1,13)]
        if month in variance and variance[month]>0 and all(v is not None and v>0 for v in previous):
            expected=.5+.5*min(1.,statistics.median(previous)/variance[month])
            maximum=max(maximum,abs(row.adaptive-expected))
            known+=1
        else:
            assert pd.isna(row.adaptive)
    assert maximum<1e-12 and known>0
    return dict(compared_months=known,maximum_error=maximum)


def prior_row(cohort,paths):
    if cohort=='US_early':
        summary=read(paths['early_results'])
        rows=summary['full_matrix']['completed_accounts']
        policy='combined'
        receipt=Path(summary['frozen_inputs']).parent/'factor_receipts.json'
    elif cohort=='US_recent':
        rows=read(paths['recent_results'])['allocation_accounts']
        rows=[r for r in rows if r['market']=='US']
        policy='baseline'
        receipt=Path(paths['recent_prepared']).parent/'factor_receipts.json'
    else:
        rows=read(paths['hk_results'])['accounts']
        rows=[r for r in rows if r['market']=='HK']
        policy='baseline_total'
        receipt=Path(paths['hk_prepared']).parent/'factor_receipts.json'
    chosen=[r for r in rows if r['policy']==policy]
    assert len(chosen)==4 and all(r['complete'] for r in chosen)
    return chosen,receipt


def stage(cohort,protocol,paths,out):
    rules=protocol['cohorts'][cohort]
    market=rules['market']
    source=paths[rules['prepared_input']]
    item=read(source)['markets'][market]
    for key in ('base_config','bridge'):
        assert sha(item[key])==item[key+'_sha256']
    for path,digest in item['input_hashes'].items():
        assert sha(path)==digest,path
    daily,extra=source_inputs(paths,market)
    model=monthly_variance_budget(daily)
    audit=scalar_check(daily,model)
    decisions=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
    executions=pd.DatetimeIndex(item['calendars']['monthly']['executions'])
    assert len(decisions)==len(executions)==rules['decisions']
    periods=decisions.to_period('M')
    last=daily.groupby(daily.index.to_period('M')).apply(lambda v:v.index[-1])
    assert list(last.reindex(periods))==list(decisions)
    calendar=xcals.get_calendar('XNYS' if market=='US' else 'XHKG')
    if market=='HK':
        source_sessions=daily.index
        idx=source_sessions.get_indexer(decisions)
        assert list(source_sessions[idx+1])==list(executions)
    else:
        assert list(executions)==[calendar.next_session(d) for d in decisions]
    constant=prewindow_constant(model.adaptive,periods[0])
    changed=daily.copy()
    pivot=decisions[len(decisions)//2]
    changed.loc[changed.index>pivot]*=1.7
    alternative=monthly_variance_budget(changed)
    pd.testing.assert_frame_equal(model.loc[:pivot.to_period('M')],alternative.loc[:pivot.to_period('M')],check_exact=True)
    assert prewindow_constant(alternative.adaptive,periods[0])==constant
    values=model.reindex(periods).reset_index(drop=True)
    assert values.notna().all().all()
    values.insert(0,'decision',decisions.strftime('%Y-%m-%d'))
    values.insert(1,'execution',executions.strftime('%Y-%m-%d'))
    values['constant']=constant
    out.mkdir(parents=True)
    path=out/'budget_schedule.csv'
    values.to_csv(path,index=False)
    model.to_csv(out/'monthly_variance_model.csv',index_label='month')
    prior,receipt=prior_row(cohort,paths)
    save(out/'prior_full_accounts.json',prior)
    if receipt.exists():
        (out/'factor_receipts.json').write_bytes(receipt.read_bytes())
    else:
        save(out/'factor_receipts.json',read(paths['early_results'])['factor_analysis'])
    item.update(budget_path=str(path),budget_sha256=sha(path),score_policy=rules['score_policy'])
    item['prior_run']=next(r['run_dir'] for r in prior if r['cost']=='standard' and r['claim']=='zero')
    deps={entry['path']:entry['sha256'] for entry in protocol['inputs'].values()}
    for file in [Path(__file__),path,out/'prior_full_accounts.json',
                 ROOT/'agent/src/quantlib/volatility_budget.py',
                 ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py',*[Path(p) for p in extra]]:
        deps[str(file)]=sha(file)
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),
         source_and_input_hashes=deps,markets={market:item}))
    save(out/'variance_verification.json',dict(cohort=cohort,constant=constant,
         min_adaptive=float(values.adaptive.min()),mean_adaptive=float(values.adaptive.mean()),
         last_calibration_month=str(periods[0]-1),first_calibration_month=str(periods[0]-12),
         adaptive_months_below_full=int(values.adaptive.lt(1).sum()),future_perturbation_invariant=True,**audit))
    print('PREPARED',cohort,len(values),'decisions',constant,flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cohort',required=True)
    args=parser.parse_args()
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    paths={name:Path(v['path']) for name,v in protocol['inputs'].items()}
    for v in protocol['inputs'].values():
        assert sha(v['path'])==v['sha256']
    stage(args.cohort,protocol,paths,HERE/'runtime'/f'inputs_{args.cohort}')


if __name__=='__main__':
    main()
