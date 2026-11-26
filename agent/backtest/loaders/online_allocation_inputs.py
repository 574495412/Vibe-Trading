"""Completed-session input admission for native mature-SMA OLMAR allocation."""
import numpy as np
import pandas as pd
from backtest.loaders.hrp_inputs import load_hrp_history


def moving_average_window(price,events,symbols,*,as_of,window=5):
    """Require source mature history and all window observations,no imputation.

History/grid/hash admission is owned by load_hrp_history. At least window+1
past closes admit the mature branch;only the last window prices enter SMA.
Known nonordinary events inside that SMA window remain unsupported.
"""
    if(type(window)is not int or window<2 or len(symbols)<1 or len(set(symbols))!=len(symbols)):
        raise ValueError('Distinct assets and window at least two required')
    names=sorted(symbols);day=pd.Timestamp(as_of)
    if day.tzinfo is not None or day not in price.index or day not in events.index:
        raise ValueError('Observed naive completed decision session required')
    if not set(names)<=set(price.columns)or not set(names)<=set(events.columns):
        raise ValueError('Exact source asset history required')
    history=price.loc[:day,names].tail(window+1)
    if len(history)!=window+1:raise ValueError('Mature OLMAR source history unavailable')
    observed=history.iloc[-window:]
    values=observed.to_numpy(dtype=float)
    if(not np.isfinite(values).all()or (values<=0).any()
       or events.loc[observed.index,names].to_numpy().any()):
        raise ValueError('Unknown price or nonordinary unit boundary in SMA window')
    return observed


def funded_reference_weights(symbols,positions,opens):
    """Source held_b adapter:normalize selected actual opening stock notionals.

Unheld entrants have zero reference mass. If none of the selected names is
held,use source init_weights uniform initialization. Cash is handled through
the unchanged external budget/owning native account,never synthetic holdings.
"""
    names=sorted(symbols)
    if not names or len(set(names))!=len(names):raise ValueError('Distinct selected assets required')
    values=[]
    for name in names:
        qty=positions.get(name,{}).get('size',0.)
        if not np.isfinite(qty)or qty<0:raise ValueError('Finite long-only funded position required')
        quote=opens.get(name)
        if qty>0 and(quote is None or not np.isfinite(quote)or quote<=0):
            raise ValueError('Admitted opening quote for selected held stock required')
        values.append(qty*quote if qty>0 else 0.)
    values=np.array(values,dtype=float);mass=values.sum()
    if not np.isfinite(mass):raise ValueError('Unrepresentable funded reference value')
    weights=values/mass if mass>0 else np.full(len(names),1/len(names))
    return pd.Series(weights,index=names,name='weight')


def price_relative_window(price, events, symbols, *, as_of):
    """Two actual completed closes for PAMR; no missing/event substitution.

    load_hrp_history owns full calendar/hash admission. Only the last two known
    sessions participate; actual execution opens are never price observations.
    """
    names = sorted(symbols)
    if not names or len(set(names)) != len(names):
        raise ValueError('Distinct selected assets required')
    day = pd.Timestamp(as_of)
    if day.tzinfo is not None or day not in price.index or day not in events.index:
        raise ValueError('Observed naive completed decision session required')
    if not set(names) <= set(price.columns) or not set(names) <= set(events.columns):
        raise ValueError('Exact source asset history required')
    history = price.loc[:day, names].tail(2)
    if len(history) != 2:
        raise ValueError('Two completed closes required for price relatives')
    flags = events.loc[history.index, names]
    if (flags.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in flags.dtypes)
            or flags.to_numpy().any()):
        raise ValueError('Unknown or nonordinary unit boundary in relative window')
    values = history.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError('Finite positive actual closes required for price relatives')
    return history


def expanding_log_history(price, events, symbols, *, as_of):
    """Past-only adjacent positive-price log returns,nonordinary days unknown.

    Source infinite-window log-moment input adaptation. Missing observations
    stay NaN;no denominator forward-fill or initial synthetic zero is added.
    Existing load_hrp_history owns hash and full-calendar admission.
    """
    names = sorted(symbols)
    if not names or len(set(names)) != len(names):
        raise ValueError('Distinct selected assets required')
    day = pd.Timestamp(as_of)
    if day.tzinfo is not None or day not in price.index or day not in events.index:
        raise ValueError('Observed naive completed decision session required')
    if not set(names) <= set(price.columns) or not set(names) <= set(events.columns):
        raise ValueError('Exact source asset history required')
    history = price.loc[:day, names].astype(float)
    flags = events.loc[history.index, names]
    if flags.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in flags.dtypes):
        raise ValueError('Known boolean event history required')
    if not np.isfinite(history.iloc[-1]).all() or (history.iloc[-1] <= 0).any():
        raise ValueError('Known positive selected decision close required')
    valid = np.isfinite(history) & history.gt(0)
    adjacent = valid & valid.shift(1, fill_value=False) & ~flags
    with np.errstate(divide='ignore', invalid='ignore'):
        result = np.log(history / history.shift(1))
    return result.where(adjacent)


def monthly_price_relative_window(price, events, symbols, *, as_of):
    """Complete actual adjacent-XNYS-month-end interval, without imputation."""
    import exchange_calendars as xcals
    names = sorted(symbols)
    if not names or len(set(names)) != len(names):
        raise ValueError('Distinct selected assets required')
    day = pd.Timestamp(as_of)
    if day.tzinfo is not None or day not in price.index or day not in events.index:
        raise ValueError('Observed naive completed decision session required')
    if not set(names) <= set(price.columns) or not set(names) <= set(events.columns):
        raise ValueError('Exact source asset history required')
    month = day.to_period('M')
    previous = month - 1
    cal = xcals.get_calendar('XNYS', start=previous.start_time - pd.Timedelta(days=7),
                            end=month.end_time.normalize() + pd.Timedelta(days=7))
    prior_end = cal.sessions_in_range(previous.start_time, previous.end_time.normalize())[-1]
    current_end = cal.sessions_in_range(month.start_time, month.end_time.normalize())[-1]
    if day != current_end:
        raise ValueError('Exact completed XNYS month end required')
    interval = cal.sessions_in_range(prior_end, current_end)
    history = price.reindex(index=interval, columns=names)
    flags = events.reindex(index=interval, columns=names)
    if (flags.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in flags.dtypes)
            or flags.to_numpy().any()):
        raise ValueError('Unknown or nonordinary unit boundary in monthly relative window')
    values = history.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError('Complete finite positive monthly interval closes required')
    return history
