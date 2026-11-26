"""Complete-XNYS-month price-only day/night inputs, without trading returns.

The caller supplies an explicitly price-only close index plus same-session
nominal OHLC. Daily unit multipliers cancel in close/open; never divide a
nominal open directly by a differently adjusted prior close. This is a local
adaptation of Lou/Polk/Skouras, not their TAQ VWAP/CRSP data contract.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.cboe_vix import _calendar


def monthly_overnight_inputs(price, nominal, blocked, decisions, eligible, *, cash_dividends_included):
    """Admit whole calendar months; missing opens never become zero day returns."""
    if cash_dividends_included is not False:
        raise ValueError('Explicit price-only cash-dividend-excluded contract required')
    if not isinstance(price,pd.DataFrame) or price.empty or not price.columns.is_unique:
        raise ValueError('Unique nonempty price axes required')
    _calendar(price.index)
    calendar=xcals.get_calendar('XNYS',
        start=price.index[0].to_period('M').start_time-pd.Timedelta(days=14),
        end=price.index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=14))
    if not isinstance(nominal,dict) or set(nominal)!={'open','high','low','close'}:
        raise ValueError('Exact same-session nominal OHLC contract required')
    for name,frame in {**nominal,'blocked':blocked}.items():
        if not isinstance(frame,pd.DataFrame) or not frame.index.equals(price.index) or not frame.columns.equals(price.columns):
            raise ValueError('Aligned '+name+' axes required')
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(t)for t in blocked.dtypes):
        raise ValueError('Known boolean nonordinary boundary panel required')
    if (not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(price.index).all()):
        raise ValueError('Unique ordered observed month-end decisions required')
    if (not isinstance(eligible,pd.DataFrame) or not eligible.index.equals(decisions)
            or not eligible.columns.equals(price.columns) or eligible.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(t)for t in eligible.dtypes)):
        raise ValueError('Boolean as-of eligibility with aligned axes required')
    valid=pd.DataFrame(True,index=price.index,columns=price.columns)
    for frame in [price,*nominal.values()]:
        if not all(pd.api.types.is_numeric_dtype(t)for t in frame.dtypes):
            raise ValueError('Numeric quote panels required')
        valid &= np.isfinite(frame)&frame.gt(0)
    high,low=nominal['high'],nominal['low'];tol=high.abs()*1e-10
    valid &= high.ge(low)
    for name in ['open','close']:
        valid &= nominal[name].ge(low-tol)&nominal[name].le(high+tol)
    valid &= np.isfinite(price.shift(1))&price.shift(1).gt(0)
    day_clear=~(blocked|blocked.shift(1,fill_value=True))
    with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
        day_log=(np.log(nominal['close'])-np.log(nominal['open'])).where(valid)
        night_log=(np.log(price)-np.log(price.shift(1))-day_log).where(valid)
        daily_day=np.expm1(day_log);daily_night=np.expm1(night_log)
    months=pd.period_range(price.index[0].to_period('M'),price.index[-1].to_period('M'),freq='M')
    monthly_day=pd.DataFrame(np.nan,index=months,columns=price.columns)
    monthly_night=monthly_day.copy();monthly_close=monthly_day.copy()
    complete=pd.DataFrame(False,index=months,columns=price.columns);identity_clear=complete.copy();ends={}
    for month in months:
        sessions=calendar.sessions_in_range(month.start_time,month.end_time.normalize());ends[month]=sessions[-1]
        complete.loc[month]=valid.reindex(sessions,fill_value=False).all(axis=0)
        identity_clear.loc[month]=day_clear.reindex(sessions,fill_value=False).all(axis=0)
        good=complete.loc[month]&identity_clear.loc[month]
        with np.errstate(over='ignore',invalid='ignore'):
            monthly_day.loc[month]=np.expm1(day_log.reindex(sessions).sum(axis=0,min_count=len(sessions))).where(good)
            monthly_night.loc[month]=np.expm1(night_log.reindex(sessions).sum(axis=0,min_count=len(sessions))).where(good)
        monthly_close.loc[month]=price.reindex(sessions).iloc[-1]
    periods=decisions.to_period('M')
    if any(day!=ends[month]for day,month in zip(decisions,periods,strict=True)):
        raise ValueError('Actual complete XNYS month-end decisions required')
    def align(frame):
        result=frame.reindex(periods).copy();result.index=decisions;return result
    monthly_night=monthly_night.replace([np.inf,-np.inf],np.nan)
    monthly_day=monthly_day.replace([np.inf,-np.inf],np.nan)
    accepted=eligible&align(complete)&align(identity_clear)&align(monthly_night.notna())
    panel=dict(close=align(monthly_close),overnight_monthly_return=align(monthly_night),selection_eligible=accepted)
    return dict(panel=panel,monthly_intraday_return=monthly_day,monthly_overnight_return=monthly_night,
        monthly_close=monthly_close,monthly_complete=complete,monthly_identity_clear=identity_clear,
        daily_intraday_return=daily_day,daily_overnight_return=daily_night)
