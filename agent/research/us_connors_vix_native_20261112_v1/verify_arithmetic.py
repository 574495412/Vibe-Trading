"""Independent scalar source reconciliation; no hypothetical account returns."""
from collections import deque
import csv
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from common import HERE, read, save, sha


def load(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    read(HERE/'independent_check_plan.json')
    out=HERE/'runtime/inputs_full_history'; price=load(out/'price.csv')
    codes=price.columns; dates=price.index
    source=HERE.parent/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    raw=ds.dataset(source).to_table(columns=['historical_symbol','date','nominal_candidate_close'],filter=ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
    raw['date']=pd.to_datetime(raw.date);raw['value']=pd.to_numeric(raw.nominal_candidate_close)
    nominal=raw.pivot(index='date',columns='historical_symbol',values='value').rename(columns=lambda s:s+'.US').reindex(index=dates,columns=codes)
    parent=HERE.parent/'us_trend_factor_native_20261112_v1/runtime/inputs_full_history'
    events=read(parent/'unit_events.json');splits={(r['symbol'],pd.Timestamp(r['date'])):r['ratio'] for r in events['pure_splits']}
    blocked={(r['symbol'],pd.Timestamp(r['date'])) for r in events['nonordinary']}
    actual_rsi=load(out/'source_rsi2.csv');actual_previous=load(out/'source_previous_rsi2.csv');actual_ma=load(out/'sma200.csv');actual_support=load(out/'support.csv')
    checked=0; known=0; max_rsi=0.;max_price=0.;max_ma=0.
    for j,symbol in enumerate(codes):
        ratio=1.;last=None;u=d=0.;count=0;window=deque(maxlen=200);previous_rsi=None
        for i,date in enumerate(dates):
            ratio*=splits.get((symbol,date),1.)
            quote=float(nominal.iloc[i,j]);value=quote*ratio if math.isfinite(quote) and quote>0 else None
            observed=float(price.iloc[i,j])
            if value is None:assert not math.isfinite(observed)
            else:
                error=abs(value/observed-1);max_price=max(max_price,error);assert error<1e-10
            if value is None:
                last=None;count=0;window.clear();rsi=None
            else:
                if last is None or (symbol,date) in blocked:
                    u=d=0.;count=0;window.clear()
                else:
                    change=value-last
                    u=u/3+(2/3)*max(change,0.)
                    d=d/3+(2/3)*max(-change,0.)
                count+=1;window.append(value);last=value
                rsi=100-100/(1+u/max(1e-10,d)) if count>=200 else None
            assert count==actual_support.iloc[i,j]
            if rsi is None:assert not math.isfinite(actual_rsi.iloc[i,j])
            else:
                error=abs(rsi-actual_rsi.iloc[i,j]);max_rsi=max(max_rsi,error);assert error<1e-8
                ma=math.fsum(window)/200;error=abs(ma/actual_ma.iloc[i,j]-1);max_ma=max(max_ma,error);assert error<1e-10;known+=1
            if previous_rsi is None:assert not math.isfinite(actual_previous.iloc[i,j])
            else:assert abs(previous_rsi-actual_previous.iloc[i,j])<1e-8
            previous_rsi=rsi;checked+=1
    macro=load(out/'macro_inputs.csv');receipt=next(r for r in read(HERE/'source_receipts.json') if Path(r['path']).name=='VIX_History.csv')
    with open(receipt['path'],newline='') as f: source_vix={pd.Timestamp(r['DATE']):float(r['CLOSE']) for r in csv.DictReader(f)}
    u=d=0.;previous=None;max_macro=0.
    for i,date in enumerate(dates):
        value=source_vix[date]
        if previous is not None:
            change=value-previous;u=u/3+(2/3)*max(change,0.);d=d/3+(2/3)*max(-change,0.)
        rsi=100-100/(1+u/max(1e-10,d));error=abs(rsi-macro.vix_rsi2.iloc[i]);max_macro=max(max_macro,error);assert error<1e-8;previous=value
    # The correction admitted intentional blank quote rows only. All earlier
    # executed raw diagnostic inputs and native result files remain identical.
    first=HERE/'runtime/inputs_initial_blank_quote_failure/diagnostics';matched=0
    for f in first.rglob('*'):
        if f.is_file():assert sha(f)==sha(out/'diagnostics'/f.relative_to(first));matched+=1
    one=load(out/'core_source_ema_rsi2_reversion.csv');two=load(out/'core_source_cum_ema_rsi2_reversion.csv')
    from src.factors.registry import Registry
    reversal=Registry().compute('core_equity_reversal_5',dict(close=price))
    selection=load(out/'entry_eligible.csv').astype(bool)&load(out/'above_ma200.csv').eq(True)
    span=dates[(dates>=pd.Timestamp('2023-03-31'))&(dates<pd.Timestamp('2026-09-30'))]
    correlations=[]
    for name,a,b in [('source_vs_reversal5',one,reversal),('cumulative_vs_reversal5',two,reversal),('cumulative_vs_source',two,one)]:
        corr=a.where(selection).loc[span].corrwith(b.where(selection).loc[span],axis=1,method='spearman').dropna()
        correlations.append(dict(pair=name,mean_daily_spearman=float(corr.mean()),observations=len(corr),duplicate_at_mean_gt_099=bool(abs(corr.mean())>.99)))
    result=dict(stock_session_states=checked,known_complete_indicator_states=known,vix_states=len(dates),max_price_relative_error=max_price,max_rsi_absolute_error=max_rsi,max_sma_relative_error=max_ma,max_macro_rsi_absolute_error=max_macro,earlier_diagnostic_files_byte_identical=matched,unique_native_diagnostics=18,executed_native_diagnostic_calls=36,correlations=correlations,account_returns_computed=False,source_arithmetic_verified=True)
    save(HERE/'independent_verification.json',result);print(result,flush=True)


if __name__=='__main__':main()
