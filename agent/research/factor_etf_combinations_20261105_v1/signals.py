"""Frozen, past-only ETF sleeve definitions; no fitting to strategy returns."""
from fractions import Fraction
import numpy as np
import pandas as pd

FACTORS = ['QUAL', 'MTUM', 'USMV', 'VLUE']
SYMBOLS = FACTORS + ['SPY', 'QQQ']


def percentile(values):
    n = len(values)
    return {s: Fraction(2*sum(x < v for x in values.values()) + sum(x == v for x in values.values()) + 1, 2*n)
            for s,v in values.items()}


def calculate(tr):
    returns = tr.pct_change(fill_method=None)
    return {'m12': (tr.shift(21)/tr.shift(252)-1).where(tr.rolling(253,min_periods=253).count()==253),
            'm6': (tr.shift(21)/tr.shift(126)-1).where(tr.rolling(127,min_periods=127).count()==127),
            'vol': returns.rolling(63, min_periods=63).std(ddof=1),
            'trend': tr/tr.rolling(200, min_periods=200).mean()-1}


def targets(features, date):
    row = {k: {s:float(v.loc[date,s]) for s in FACTORS} for k,v in features.items()}
    if not all(np.isfinite(v) for x in row.values() for v in x.values()):
        raise ValueError('Missing factor input; no imputation')
    if any(v <= 0 for v in row['vol'].values()):
        raise ValueError('Zero or negative volatility cannot define inverse weights')
    p12, p6 = percentile(row['m12']), percentile(row['m6'])
    ranking = sorted(FACTORS, key=lambda s: (-(p12[s]+p6[s]),s))
    inv = {s:1/row['vol'][s] for s in FACTORS}; total = sum(inv.values())
    weights = {'quality_momentum': {'QUAL':.5, 'MTUM':.5},
               'inverse_vol_four': {s:v/total for s,v in inv.items()},
               'relative_momentum_two': {s:.5 for s in ranking[:2]},
               'absolute_relative_momentum_two': {s:.5 for s in ranking[:2] if row['trend'][s] > 0},
               'equal_four': {s:.25 for s in FACTORS}}
    weights.update({s+'_buyhold':{s:1.} for s in SYMBOLS})
    return {'features':row, 'ranking':ranking, 'weights':weights}


def form(data, calendar):
    prices = data['prices']; idx = calendar.loc['2013-01-01':'2026-09-30'].index
    close = pd.DataFrame({s:{pd.Timestamp(d):float(r['close']) for d,r in rows.items()} for s,rows in prices.items()}).reindex(idx)
    div = pd.DataFrame(0.,index=idx,columns=SYMBOLS)
    for s,rows in data['dividends'].items():
        for d,a in rows.items():
            if pd.Timestamp(d) in div.index: div.loc[d,s]=float(a['amount'])
    ret = (close+div)/close.shift(1)-1
    tr = (1+ret).cumprod(skipna=True)
    # First observed quote is an index base, not a fabricated prior return.
    for s in SYMBOLS:
        first = close[s].first_valid_index(); tr.loc[first,s]=1.
    features = calculate(tr)
    dates = calendar.loc['2014-12-31':'2026-09-30'].index
    months = dates.to_period('M')
    monthends = [d for i,d in enumerate(dates) if i == len(dates)-1 or months[i] != months[i+1]]
    formed = {str(d.date()): targets(features,d) for d in monthends}
    # Prove no dependence on later observations at every formation date.
    for d, row in formed.items():
        truncated = targets(calculate(tr.loc[:d]),pd.Timestamp(d))
        assert row == truncated
    return formed, tr
