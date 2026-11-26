"""Pinned Python IndRetBig's equal-weight leader-return information proxy."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    'id': 'core_industry_leader_return',
    'nickname': 'FF48行业龙头收益信息传导',
    'theme': ['momentum'],
    'formula_latex': r'S_{i,t}=mean_{j\in FF48_i,RK_{j,t}>0.7}(r_{j,t});\quad RK_{i,t}<0.7',
    'columns_required': ['close'],
    'extras_required': ['monthly_price_return','industry_ff48','market_value_proxy'],
    'universe': ['equity_us'], 'frequency': ['1M'],
    'decay_horizon': 21, 'min_warmup_bars': 0, 'stage': 'research',
    'notes': 'Pinned OpenSourceAP9f053 PythonIndRetBig:average cap-rank/N,leaders>0.7,recipients<0.7,exact0.7excluded;oldStata leader>=0.7 differs. Same completed month arithmetic mean,no cap weighting/extra lag. Local fixed2022US495,SECanchorFF48,reported-share/nominal-price proxy,priceonly returns and strict known recipient dependencies differ from CRSPret/current companyME/source missing-data reassignment. Native industry_peer_inputs owns source/clock/class/cap admission. Information-transmission proxy,not direct policy exposure,news sentiment or source-paper portfolio replication;no new independent event class.',
}


def compute(panel):
    close = panel['close']
    if (not isinstance(close.index,pd.DatetimeIndex) or not close.index.is_unique
            or not close.index.is_monotonic_increasing):
        raise ValueError('Unique ordered monthly date index required')
    months = close.index.tz_localize(None).to_period('M')
    if not months.is_unique or (len(months)>1 and not np.all(np.diff(months.asi8)==1)):
        raise ValueError('Consecutive calendar months required')
    returns = panel['monthly_price_return'].astype(float)
    caps = panel['market_value_proxy'].astype(float)
    groups = panel['industry_ff48'].astype(float)
    returns = returns.where(np.isfinite(returns)&returns.ge(-1))
    caps = caps.where(np.isfinite(caps)&caps.gt(0))
    groups = groups.where(np.isfinite(groups)&groups.eq(np.floor(groups))&groups.ge(1)&groups.le(48))
    result = pd.DataFrame(np.nan,index=close.index,columns=close.columns)
    for day in close.index:
        for code in groups.loc[day].dropna().unique():
            names = groups.columns[groups.loc[day].eq(code)]
            rank = caps.loc[day,names].rank(method='average',pct=True)
            leaders = names[rank.gt(.7)]
            observed = returns.loc[day,leaders].dropna()
            if observed.empty: continue
            # Match source's arithmetic group mean; input reduction is native.
            value = float(observed.mean())
            if np.isfinite(value): result.loc[day,names[rank.lt(.7)]] = value
    return result
