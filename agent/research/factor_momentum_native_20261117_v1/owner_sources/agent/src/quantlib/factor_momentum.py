"""Local factor-momentum weights from matured native diagnostic group returns.

These are predictive diagnostics, not funded factor-portfolio accounts. Source
working-paper direction is retained; the Alpha158/cash-stock mapping is local.
"""
import numpy as np
import pandas as pd


def diagnostic_group_spread(equity):
    if not isinstance(equity,pd.DataFrame)or list(equity.columns)!=[f'Group_{i}'for i in range(1,6)]:
        raise ValueError('Exactly five native diagnostic groups required')
    if not equity.index.is_unique or not equity.index.is_monotonic_increasing or equity.empty:
        raise ValueError('Ordered unique diagnostic rows required')
    values=equity.astype(float)
    if not(np.isfinite(values)&values.gt(0)).all().all():
        raise ValueError('Finite positive native cumulative group indices required')
    previous=values.shift(1);previous.iloc[0]=1.
    returns=values.div(previous)-1
    return returns.Group_5-returns.Group_1


def matured_factor_momentum_weights(spreads,endpoints,maturity,decisions):
    """Sign of12 exact prior end-month average diagnostic spreads, L1 weights.

No current-month return is used. All factors need all12prior months and known
maturity at the decision;missing data never becomes a sign or equal fallback.
Zero mean has zero weight, an explicit local edge convention.
    """
    if not isinstance(spreads,pd.DataFrame)or spreads.empty or not spreads.index.is_unique or not spreads.index.is_monotonic_increasing or not spreads.columns.is_unique:
        raise ValueError('Unique ordered factor diagnostic panel required')
    if not isinstance(endpoints,pd.Series)or not endpoints.index.equals(spreads.index):
        raise ValueError('Exact aligned economic endpoint clocks required')
    if not isinstance(maturity,pd.Series)or not maturity.index.equals(spreads.index):
        raise ValueError('Exact aligned explicit maturity clocks required')
    if not isinstance(decisions,pd.Series)or decisions.empty or not decisions.index.is_unique or not decisions.index.is_monotonic_increasing:
        raise ValueError('Explicit ordered decision clocks required')
    def clocks(values):
        parsed=[pd.Timestamp(x)for x in values]
        if any(pd.isna(x)or x.tzinfo is None for x in parsed):raise ValueError('Timezone-aware clocks required')
        return pd.DatetimeIndex(parsed).tz_convert('UTC')
    ends=clocks(endpoints);available=clocks(maturity);observed=clocks(decisions)
    if not ends.is_unique or not ends.is_monotonic_increasing or (available<ends).any() or not observed.is_monotonic_increasing:
        raise ValueError('Ordered economic endpoints and availability no earlier than endpoints required')
    months=ends.tz_localize(None).to_period('M')
    if not months.is_unique:raise ValueError('One diagnostic endpoint per calendar month required')
    positions={month:i for i,month in enumerate(months)}
    weights=pd.DataFrame(np.nan,index=decisions.index,columns=spreads.columns)
    proof=[]
    for label,clock in zip(decisions.index,observed,strict=True):
        month=clock.tz_localize(None).to_period('M')
        target=[month-i for i in range(12,0,-1)]
        rows=[positions[m]for m in target if m in positions]
        reason='known'
        if len(rows)!=12:reason='unknown_missing_calendar_month'
        elif (available[rows]>clock).any():reason='unknown_unmatured_endpoint'
        else:
            values=spreads.iloc[rows].to_numpy(dtype=float)
            if not np.isfinite(values).all():reason='unknown_missing_factor_spread'
            else:
                signed=np.sign(values.mean(axis=0));norm=np.abs(signed).sum()
                if norm==0:reason='unknown_all_zero_history'
                else:weights.loc[label]=signed/norm
        proof.append(dict(decision=str(label),decision_at=clock.isoformat(),status=reason,
            required_end_months=[str(m)for m in target],source_positions=rows,
            maximum_source_maturity=available[rows].max().isoformat()if rows else None))
    return weights,proof
