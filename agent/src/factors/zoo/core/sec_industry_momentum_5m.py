"""Source-bound, cap-proxy-weighted SEC industry momentum research adaptation.

Independent standard arithmetic following OpenSourceAP 9f053398c4995651d822e90d81526d0644c6f3e5
IndMom's five actual lagged months (despite its six-month comment). Fixed SEC
anchor SIC and reported-share cap proxies differ from CRSP source fields.
"""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    'id': 'core_sec_industry_momentum_5m',
    'nickname': 'SEC anchor industry momentum, five lagged months',
    'theme': ['momentum'],
    'formula_latex': r'I_{g,t}=\frac{\sum_{i\in g}ME_{i,t}(\prod_{k=1}^{5}(1+r_{i,t-k})-1)}{\sum_{i\in g}ME_{i,t}}',
    'columns_required': ['close'],
    'extras_required': ['monthly_total_return', 'industry_code', 'market_value_proxy'],
    'universe': ['equity_us'], 'frequency': ['1M'],
    'decay_horizon': 21, 'min_warmup_bars': 6, 'stage': 'research',
    'notes': ('Local source adaptation, not exact CRSP/paper reproduction. Five consecutive '
              'complete lagged monthly total returns, current positive cap proxy, same-date '
              'two-digit SEC SIC. Minimum five valid peers and80% of all classified group '
              'members; include self per source. Missing/invalid observations unknown, '
              'never zero-filled. Registry additionally masks each recipient with a '
              'missing current declared dependency, unlike source group reassignment. '
              'Original share and source publication clocks must be '
              'admitted by input preparation, not inferred by this formula.'),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel['close']
    if not isinstance(close.index, pd.DatetimeIndex) or not close.index.is_unique or not close.index.is_monotonic_increasing:
        raise ValueError('Unique ascending monthly DatetimeIndex required')
    months = close.index.tz_localize(None).to_period('M')
    if not months.is_unique or (len(months)>1 and not np.all(np.diff(months.asi8)==1)):
        raise ValueError('Exactly one consecutive calendar month per row; no row compression')
    for name in __alpha_meta__['extras_required']:
        value = panel[name]
        if not isinstance(value, pd.DataFrame) or not value.index.equals(close.index) or not value.columns.equals(close.columns):
            raise ValueError('Aligned monthly peer input axes required')
    returns = panel['monthly_total_return'].astype(float)
    weights = panel['market_value_proxy'].astype(float)
    codes = panel['industry_code'].astype(float)
    returns = returns.where(np.isfinite(returns) & returns.ge(-1.))
    # Shift first: a contemporaneous return is not part of formation momentum.
    gross = (1+returns).shift(1)
    momentum = gross.rolling(5, min_periods=5).apply(np.prod, raw=True)-1
    momentum = momentum.where(np.isfinite(momentum))
    valid_codes = np.isfinite(codes) & codes.eq(np.floor(codes)) & codes.ge(1) & codes.le(99)
    result = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for row in range(len(close)):
        groups = codes.iloc[row].where(valid_codes.iloc[row])
        for industry in groups.dropna().unique():
            members = groups.eq(industry)
            m, w = momentum.iloc[row][members], weights.iloc[row][members]
            valid = m.notna() & np.isfinite(w) & w.gt(0)
            count = int(valid.sum())
            if count<5 or count*5<int(members.sum())*4:
                continue
            # Normalize before summing, preserving cap-scale invariance without
            # overflow from a large but finite market-cap unit conversion.
            normalized = w[valid]/w[valid].max()
            score = float(np.dot(m[valid], normalized)/normalized.sum())
            if np.isfinite(score):
                # Source assigns the group value also to members whose own
                # return/weight was not valid for constructing that group.
                result.iloc[row, np.flatnonzero(members.to_numpy())] = score
    return result
