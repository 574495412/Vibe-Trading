"""Native Qlib-source next-close to following-close price-only labels."""
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar

def source_daily_price_labels(close,*,event_mask):
    """Return close[t+2]/close[t+1]-1 on complete XNYS sessions.

    Future outcomes cannot be used until label_end. Missing future prices
    remain UNKNOWN; calendar endpoints do not imply data availability. Caller
    owns currency, nominal units, security identity and event completeness.
    """
    if not isinstance(close,pd.DataFrame)or close.empty or not close.columns.is_unique:
        raise ValueError('Nonempty unique-stock price panel required')
    cal=_calendar(close.index)
    if (not isinstance(event_mask,pd.DataFrame)or not event_mask.index.equals(close.index)
        or not event_mask.columns.equals(close.columns)or event_mask.isna().any().any()
        or not all(pd.api.types.is_bool_dtype(t)for t in event_mask.dtypes)):
        raise ValueError('Aligned known Boolean event mask required')
    price=close.astype(float);good=np.isfinite(price)&price.gt(0)
    known=good&good.shift(-1,fill_value=False)&good.shift(-2,fill_value=False)
    known &= ~event_mask.shift(-1,fill_value=True)&~event_mask.shift(-2,fill_value=True)
    labels=(price.shift(-2)/price.shift(-1)-1).where(known)
    positions=cal.sessions.get_indexer(close.index)
    return dict(labels=labels,label_start=pd.Series(cal.sessions[positions+1],index=close.index),
                label_end=pd.Series(cal.sessions[positions+2],index=close.index),
                return_basis='price_only_excluding_all_cash_dividends',source_lags=[1,2])
