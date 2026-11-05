"""Fixed, past-only factors and combinations for one registered research family."""
from __future__ import annotations
import numpy as np
import pandas as pd
from fractions import Fraction

from src.factors.zoo.core import market_residual_momentum


def downside_risk(close, window=63):
    returns=close.pct_change(fill_method=None)
    return -(returns.clip(upper=0).pow(2).rolling(window,min_periods=window).mean()**.5)


def signed_trend_r2(close, window=126):
    def score(values):
        if not np.isfinite(values).all() or (values<=0).any(): return np.nan
        y=np.log(values); y=y-y.mean()
        x=np.arange(len(y),dtype=float); x=x-x.mean()
        yy=float(y@y); xx=float(x@x)
        if yy<=0 or xx<=0: return np.nan
        xy=float(x@y)
        return float(np.sign(xy)*min(1.,xy*xy/(xx*yy)))
    return close.rolling(window,min_periods=window).apply(score,raw=True)


def price_factors(close, benchmark):
    if not close.index.equals(benchmark.index): raise ValueError('Benchmark calendar mismatch')
    prices=close.where(np.isfinite(close)&(close>0))
    repeated=pd.DataFrame({s:benchmark for s in close},index=close.index)
    return {'M':(prices.shift(21)/prices.shift(252)-1).where(prices.rolling(253,min_periods=253).count()==253),
            'R':market_residual_momentum.compute({'close':prices,'benchmark_close':repeated}),
            'D':downside_risk(prices),'T':signed_trend_r2(prices)}


def percentile(values):
    """Equal observed values receive equal scores; unknowns are not replaced."""
    data=pd.Series(values,dtype=float)
    if not np.isfinite(data).all(): raise ValueError('Rank only the common finite universe')
    return {s:Fraction(str(rank))/len(data) for s,rank in data.rank(method='average').items()}


def targets(symbols, eligible, known_scores):
    """The frozen 32/48 budgets, with all negative known values retained."""
    from decimal import Decimal as D
    if len(symbols)!=10 or len(set(symbols))!=10: raise ValueError('Fixed ten-member pool required')
    if not set(known_scores)<=set(eligible)<=set(symbols): raise ValueError('Invalid known or eligible set')
    ranking=sorted(known_scores,key=lambda s:(-known_scores[s],s))
    selected=ranking[:5] if len(ranking)>=5 else []
    weights={s:D('.032') if s in eligible else D(0) for s in symbols}
    for s in selected: weights[s]+=D('.48')*len(known_scores)/10/5
    return {'selected':selected,'ranking':ranking,'weights':{s:str(w) for s,w in weights.items()}}
