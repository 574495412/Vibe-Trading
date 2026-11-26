"""As-of price-history inputs for the existing native HRP allocation method.

Local source contract. No rankings, position simulation or return attribution.
"""
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar


def load_hrp_history(price_path,price_sha256,event_path,event_sha256):
    frames=[]
    for filename,digest in [(price_path,price_sha256),(event_path,event_sha256)]:
        path=Path(filename)
        if path.stat().st_size>32*1024**2 or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Exact bounded HRP input bytes required')
        frames.append(pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip'))
    price,events=frames;_calendar(price.index)
    if (not price.columns.is_unique or not price.index.equals(events.index)
            or not price.columns.equals(events.columns)or events.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t)for t in events.dtypes)):
        raise ValueError('Aligned known nonordinary-event history required')
    return price,events


def hrp_price_window(price,events,symbols,*,as_of,lookback=252,min_observations=126):
    """Exact prior-close window, dropping invalid joint observations, never stocks.

    Return prices are from the existing pure-split price index, excluding cash
    dividends. Existing nonordinary event-day returns are unknown. This is a
    declared price-risk proxy, not a total-wealth or historical-feed certificate.
    """
    if (type(lookback)is not int or type(min_observations)is not int
            or lookback<2 or not 2<=min_observations<=lookback):
        raise ValueError('Valid fixed HRP observation counts required')
    if not isinstance(symbols,(list,tuple))or len(symbols)<2 or len(set(symbols))!=len(symbols):
        raise ValueError('At least two distinct selected stocks required')
    names=sorted(symbols);day=pd.Timestamp(as_of)
    if day.tzinfo is not None or day!=day.normalize()or day not in price.index:
        raise ValueError('Observed naive completed decision session required')
    if not set(names)<=set(price.columns)or not price.index.equals(events.index)or not price.columns.equals(events.columns):
        raise ValueError('Selected stocks must have aligned cached histories')
    prices=price.loc[:day,names].tail(lookback+1)
    if len(prices)!=lookback+1:raise ValueError('Full fixed HRP formation calendar unavailable')
    values=prices.to_numpy(dtype=float)
    valid=np.isfinite(values[1:])&np.isfinite(values[:-1])&(values[1:]>0)&(values[:-1]>0)
    flags=events.loc[prices.index[1:],names]
    if flags.isna().any().any()or not all(pd.api.types.is_bool_dtype(t)for t in flags.dtypes):
        raise ValueError('Known boolean HRP event states required')
    result=np.full(valid.shape,np.nan)
    np.divide(values[1:],values[:-1],out=result,where=valid)
    result-=1.
    result[flags.to_numpy(dtype=bool)]=np.nan
    frame=pd.DataFrame(result,index=prices.index[1:],columns=names)
    frame=frame.loc[np.isfinite(result).all(axis=1)]
    if len(frame)<min_observations:raise ValueError('Insufficient admitted joint HRP observations')
    if (frame.var(ddof=1)<=0).any():raise ValueError('Positive empirical HRP variances required')
    return frame
