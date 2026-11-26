"""Prepare cached native Registry panels, never funded portfolio returns."""
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from src.factors.registry import Registry
from common import HERE, ROOT, read, save, sha, verify_freeze

VOLUME = {'qlib158_wvma20','qlib158_vma20','qlib158_corr20','qlib158_cord20'}

def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    protocol=verify_freeze()
    source=ROOT/'agent/research/us_risk_budget_price_return_native_20261111_v1/runtime/inputs_recent/prepared.json'
    prepared=read(source);item=prepared['markets']['US']
    for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
    assert sha(item['bridge'])==item['bridge_sha256']
    assert sha(item['base_config'])==item['base_config_sha256']
    close_path=ROOT/'agent/research/high52_momentum_native_20261106_v1/inputs/US/total_return.csv'
    close=panel(close_path);codes=close.columns
    assert len(codes)==495
    prices=close.where(np.isfinite(close)&close.gt(0)).copy()
    # Preserve ordinary-session identity boundaries already used by the early
    # cohort studies; do not learn from pre-distribution when-issued quotes.
    for symbol,first in {'CARR.US':'2020-04-03','OTIS.US':'2020-04-03','VNT.US':'2020-10-09'}.items():
        if symbol in prices:prices.loc[prices.index<pd.Timestamp(first),symbol]=np.nan
    monthly=pd.DatetimeIndex(prices.groupby(prices.index.to_period('M')).tail(1).index)
    dates=monthly[(monthly>=pd.Timestamp('2021-01-01'))&(monthly<pd.Timestamp('2026-09-01'))]
    evaluations=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
    assert evaluations.isin(dates).all()
    deps={str(p):sha(p) for p in [source,close_path,Path(item['bridge']),Path(item['base_config']),Path(__file__),HERE/'common.py']}
    volume=pd.DataFrame(np.nan,index=prices.index,columns=codes)
    baseline_live=pd.DataFrame(np.nan,index=evaluations,columns=codes)
    for entry in yaml.safe_load(Path(item['bridge']).read_text())['sources']:
        symbol=entry['symbol']
        if symbol not in codes:continue
        path=Path(entry['path']);deps[str(path)]=sha(path);frame=panel(path)
        volume[symbol]=frame['volume'].reindex(prices.index)
        baseline_live[symbol]=frame['score_monthly_baseline'].reindex(evaluations)
    volume=volume.where(np.isfinite(volume)&volume.ge(0))
    registry=Registry()
    save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in protocol['factor_ids']})
    raw={}
    raw['core_momentum_252_21']=registry.compute('core_momentum_252_21',dict(close=prices,cash_dividend=prices*0,split_ratio=prices*0+1)).reindex(dates)
    raw['core_momentum_acceleration_231_21']=registry.compute('core_momentum_acceleration_231_21',dict(close=prices)).reindex(dates)
    raw['core_filing_response_excess_return']=pd.DataFrame(np.nan,index=dates,columns=codes)
    root=ROOT/'agent/research/equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all'
    # These are actual previous native Registry outputs with accepted SEC clocks.
    # Reuse their exact evaluation cells. No fabricated pre-2023 filing history.
    for name,file in zip(protocol['factor_ids'][:3],['raw_momentum.csv','raw_acceleration.csv','raw_filing.csv']):
        path=root/file;deps[str(path)]=sha(path);frame=panel(path)
        assert frame.index.equals(evaluations) and frame.columns.equals(codes)
        raw[name].loc[evaluations]=frame
    eligibility=raw['core_momentum_252_21'].notna()&raw['core_momentum_acceleration_231_21'].notna()
    baseline=(2*raw['core_momentum_252_21'].where(eligibility).rank(axis=1,pct=True)+raw['core_momentum_acceleration_231_21'].where(eligibility).rank(axis=1,pct=True))/3
    baseline.loc[evaluations]=baseline_live
    eligible=baseline.notna()
    pivot=pd.Timestamp('2024-12-31')
    altered=dict(close=prices.copy(),volume=volume.copy())
    altered['close'].loc[prices.index>pivot]*=11
    altered['volume'].loc[prices.index>pivot]*=17
    for name in protocol['factor_ids'][3:]:
        window=61 if name=='qlib158_roc60' else 60 if name=='qlib158_std60' else 21 if name=='qlib158_roc20' or name in VOLUME else 20
        complete=prices.notna().rolling(window,min_periods=window).sum().eq(window)
        if name in VOLUME:complete &= volume.notna().rolling(21,min_periods=21).sum().eq(21)&volume.gt(0)
        raw[name]=registry.compute(name,dict(close=prices,volume=volume)).where(complete).reindex(dates).where(eligible)
        changed=registry.compute(name,altered).where(complete).reindex(dates).where(eligible)
        pd.testing.assert_frame_equal(raw[name].loc[:pivot],changed.loc[:pivot],check_exact=True)
    for name in raw:raw[name]=raw[name].where(eligible)
    end_dates=pd.Series([monthly[monthly>d][0] for d in dates],index=dates)
    labels=pd.DataFrame([prices.loc[end_dates.loc[d]].div(prices.loc[d]).sub(1) for d in dates],index=dates,columns=codes).where(eligible)
    # Exclude all known nonordinary event-crossing stock labels. These are
    # characteristics' gross conditional labels, never funded net cash returns.
    events=read(item['base_config'])['us_corporate_actions'];censored=[]
    for event in events:
        if event['kind'] in {'split','cash_dividend'}:continue
        symbol=event['symbol'];day=pd.Timestamp(event['date'])
        if symbol not in codes:continue
        affected=dates[(dates<day)&end_dates.ge(day).to_numpy()]
        for d in affected:
            if pd.notna(labels.at[d,symbol]):censored.append(dict(symbol=symbol,decision=str(d.date()),kind=event['kind']))
            labels.at[d,symbol]=np.nan
    out=HERE/'runtime/features';out.mkdir(parents=True,exist_ok=False)
    baseline.to_csv(out/'baseline.csv');labels.to_csv(out/'labels.csv');end_dates.to_csv(out/'label_ends.csv')
    for name,frame in raw.items():frame.to_csv(out/(name+'.csv'))
    coverage={name:dict(training_before_eval_known=int(frame.loc[frame.index<evaluations[0]].notna().sum().sum()),evaluation_known=int(frame.loc[evaluations].notna().sum().sum()),evaluation_eligible=int(eligible.loc[evaluations].sum().sum())) for name,frame in raw.items()}
    save(out/'verification.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_dependencies=deps,rows=len(dates),codes=len(codes),evaluation_dates=[str(d.date()) for d in evaluations],coverage=coverage,censored_event_labels=censored,
        price_and_volume_future_perturbation_invariant=True,evaluation_baseline_exact_preserved=True,volume_epoch=str(volume.dropna(how='all').index[0].date()),
        label_basis='Cached adjusted economic close reference,conditional gross month-end labels;not price-only funded net returns. Existing reference vintage and historical corrections remain limitations.',
        pre_evaluation_baseline_role='Price-arm eligibility only for model training;not a backtested account',new_market_requests=0,new_dividend_requests=0))
    print('PREPARED',len(dates),'months',len(codes),'codes',len(evaluations),'evaluation months',flush=True)

if __name__=='__main__':main()
