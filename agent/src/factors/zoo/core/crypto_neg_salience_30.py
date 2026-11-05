"""Negative 30-day BTC-relative salience premium for completed crypto bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_crypto_neg_salience_30",
    "nickname": "加密三十日负显著性溢价（BTC 基准）",
    "theme": ["sentiment", "reversal"],
    "formula_latex": r"-[\sum_{j=1}^{30}w_j r_j/\sum_{j=1}^{30}w_j-\bar r],\quad w_j=0.7^{\operatorname{rank}_{\downarrow}(s_j)},\ s_j=|r_j-r_{BTC,j}|/(|r_j|+|r_{BTC,j}|+0.1)",
    "columns_required": ["close"],
    "universe": ["crypto"],
    "frequency": ["1d"],
    "decay_horizon": 7,
    "min_warmup_bars": 31,
    "stage": "validated",
    "notes": (
        "BTCUSDT must be present as the same-source completed UTC benchmark and is "
        "not scored. Thirty daily log returns require 31 consecutive finite positive "
        "closes for each asset and BTC. Rank salience within the 30 dates descending, "
        "using average ties, and weight by 0.7 raised to the one-based rank. "
        "The prior history and assets have been studied; missing bars stay unknown. "
        "Inspired by cryptocurrency salience research (https://livrepository.liverpool.ac.uk/"
        "3182764/1/Salience_Theory_on_Cryptocurrency_Market%20%282%29.pdf); "
        "a BTC proxy, daily horizon and perpetual market differ from the original. "
        "The pre-registered 7-day Binance Monday historical test passed the default statistical "
        "screen, but not the optional 3.5 random-control threshold; the 1-day Strict "
        "screen did not pass. Results on OKX were mixed and recent costed returns "
        "were negative. In later overlapping weekday sensitivity checks, three of seven "
        "weekday series exceeded a paired random-control t of 2 in 2025-2026 with five "
        "shuffles; four did so with 1,000 shuffles on the matched set. Near-threshold "
        "results are sensitive to the null setup and are not independent evidence. "
        "This statistical stage does not establish independent alpha, "
        "profitable execution, production eligibility or future performance."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Calculate negative weighted-minus-ordinary return using BTC reference."""
    close=panel['close']
    if not isinstance(close,pd.DataFrame):
        raise TypeError('close must be a DataFrame')
    index=close.index
    if not isinstance(index,pd.DatetimeIndex) or index.tz is None or str(index.tz)!='UTC':
        raise ValueError('daily input must have UTC-midnight DatetimeIndex labels')
    if not index.is_unique or not index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError('indices must be unique and increasing and columns must be unique')
    if not index.equals(index.normalize()):
        raise ValueError('daily input must have UTC-midnight DatetimeIndex labels')
    if len(index)>1 and not (index[1:]-index[:-1]==pd.Timedelta(days=1)).all():
        raise ValueError('daily input must use a complete grid; retain gaps as NaN')
    if 'BTCUSDT' not in close.columns:
        raise ValueError('close must contain BTCUSDT as the explicit BTC benchmark')
    values=close.astype(float).where(lambda x:np.isfinite(x)&(x>0))
    returns=np.log(values.div(values.shift(1))).replace([np.inf,-np.inf],np.nan)
    market=returns['BTCUSDT']
    result=pd.DataFrame(np.nan,index=index,columns=close.columns)
    for i in range(30,len(index)):
        block=returns.iloc[i-29:i+1];reference=market.iloc[i-29:i+1]
        if reference.isna().any():continue
        valid=block.notna().all(axis=0);valid.loc['BTCUSDT']=False
        if not valid.any():continue
        r=block.loc[:,valid]
        metric=(r.sub(reference,axis=0).abs()).div(r.abs().add(reference.abs(),axis=0)+.1)
        weights=.7**metric.rank(axis=0,ascending=False,method='average')
        result.loc[index[i],r.columns]=-((weights*r).sum(axis=0)/weights.sum(axis=0)-r.mean(axis=0))
    return result
