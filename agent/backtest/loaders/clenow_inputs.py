"""Local complete-close features for the pinned weekly allocation strategy.
No ranking,weight allocation or funded account calculation in this input owner.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def clenow_weekly_calendar(sessions,start,end):
    """Source first evaluation close and last session no later than Wednesday.
    Orders execute at the following observed session open. Holiday-shortened
    weeks use Tuesday when Wednesday is closed,as pinned source IS_TRADING_DAY.
    """
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    if not isinstance(sessions,pd.DatetimeIndex) or not sessions.is_unique or not sessions.is_monotonic_increasing or sessions.tz is not None:raise ValueError('Ordered naive exchange sessions required')
    if start not in sessions or end not in sessions:raise ValueError('Observed evaluation boundaries required')
    pairs=[]
    for i,day in enumerate(sessions[:-1]):
        nxt=sessions[i+1]
        if start<=day<end and (day==start or (day.dayofweek<=2 and nxt.dayofweek>2)) and nxt<=end:pairs.append(dict(decision=str(day.date()),execution=str(nxt.date())))
    return pairs


def clenow_completed_inputs(ohlc,feature_close,market_close):
    if set(ohlc)!={'open','high','low','close'}:raise ValueError('Four nominal OHLC panels required')
    idx=feature_close.index;cols=feature_close.columns
    if not isinstance(idx,pd.DatetimeIndex) or idx.empty or idx.tz is not None or not idx.is_unique or not idx.is_monotonic_increasing or not cols.is_unique:raise ValueError('Unique ordered observed price grid required')
    if any(not f.index.equals(idx) or not f.columns.equals(cols) for f in ohlc.values()) or not market_close.index.equals(idx):raise ValueError('Exactly aligned price/market axes required')
    cal=xcals.get_calendar('XNYS',start=idx[0]-pd.Timedelta(days=7),end=idx[-1]+pd.Timedelta(days=7))
    if not idx.equals(cal.sessions_in_range(idx[0],idx[-1])):raise ValueError('Complete XNYS calendar required')
    valid=feature_close.gt(0)&np.isfinite(feature_close)
    for f in ohlc.values():valid &= f.gt(0)&np.isfinite(f)
    tolerance=ohlc['high']*1e-10
    valid &= ohlc['high'].ge(ohlc['low'])&ohlc['open'].le(ohlc['high']+tolerance)&ohlc['close'].le(ohlc['high']+tolerance)&ohlc['open'].ge(ohlc['low']-tolerance)&ohlc['close'].ge(ohlc['low']-tolerance)
    price=feature_close.where(valid);ratio=price/ohlc['close'];high=ohlc['high']*ratio;low=ohlc['low']*ratio;previous=price.shift(1)
    tr=np.maximum(high-low,np.maximum((high-previous).abs(),(low-previous).abs()))
    returns=price.div(previous).sub(1)
    atr=tr.rolling(20,min_periods=20).mean();ma100=price.rolling(100,min_periods=100).mean();maximum=returns.abs().rolling(90,min_periods=90).max()
    market=market_close.where(np.isfinite(market_close)&market_close.gt(0));ma10=market.rolling(10,min_periods=10).mean();ma200=market.rolling(200,min_periods=200).mean();known=ma10.notna()&ma200.notna()
    gate=ma10.gt(ma200).where(known)
    return dict(panel=dict(close=price,price_return=returns),close=price,atr20=atr,above_ma100=price.gt(ma100).where(ma100.notna()&price.notna()),max_abs_move90=maximum,entry_allowed=gate,market_ma10=ma10,market_ma200=ma200,
        notes='Economic feature OHLC scaled from nominal bars to inherited feature-close units;20simple-mean TR,100close SMA,90absolute close-return max;SPYprice proxy10/200SMA. No company or market return prediction claimed.')
