"""Local complete-calendar monthly endpoints for share-volume interactions.
No factor ranking or funded-account simulation. Source share units stay explicit.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def monthly_share_volume_inputs(close,volume,decisions,eligible):
    if not isinstance(close,pd.DataFrame) or not close.index.equals(volume.index) or not close.columns.equals(volume.columns):raise ValueError('Aligned close/share-volume panels required')
    if not isinstance(close.index,pd.DatetimeIndex) or close.index.tz is not None or not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:raise ValueError('Unique ordered naive exchange labels required')
    cal=xcals.get_calendar('XNYS',start=close.index[0]-pd.Timedelta(days=35),end=close.index[-1]+pd.Timedelta(days=35))
    if not close.index.equals(cal.sessions_in_range(close.index[0],close.index[-1])):raise ValueError('Complete XNYS session grid required')
    if not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(close.index).all():raise ValueError('Observed ordered decisions required')
    if not eligible.index.equals(decisions) or not eligible.columns.equals(close.columns) or eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(v) for v in eligible.dtypes):raise ValueError('As-of selection eligibility required')
    months=pd.period_range(close.index[0].to_period('M'),close.index[-1].to_period('M'),freq='M');monthly_close=pd.DataFrame(np.nan,index=months,columns=close.columns);monthly_volume=monthly_close.copy();complete=pd.DataFrame(False,index=months,columns=close.columns);month_ends={}
    coverage=[]
    for month in months:
        sessions=cal.sessions_in_range(month.start_time,month.end_time.normalize());month_ends[month]=sessions[-1]
        prices=close.reindex(sessions).to_numpy(dtype=float)
        # Fix the reduction order independently of pandas block layout. A
        # future-only assignment can change C/F strides without changing past
        # values;NumPy otherwise may sum fractional source volumes differently.
        shares=np.ascontiguousarray(volume.reindex(sessions).to_numpy(dtype=float))
        pv=np.isfinite(prices).all(axis=0)&(prices>0).all(axis=0);vv=np.isfinite(shares).all(axis=0)&(shares>=0).all(axis=0)
        monthly_close.loc[month]=np.where(pv,prices[-1],np.nan);monthly_volume.loc[month]=np.where(vv,shares.sum(axis=0),np.nan);complete.loc[month]=pv&vv
        coverage.append(dict(month=str(month),sessions=len(sessions),complete_price_stocks=int(pv.sum()),complete_volume_stocks=int(vv.sum())))
    periods=decisions.to_period('M')
    if any(day!=month_ends[month] for day,month in zip(decisions,periods,strict=True)):raise ValueError('Decisions must be actual completed month ends')
    # Five lagged monthly returns require SIX consecutive calendar endpoints.
    price_window=monthly_close.shift(1).rolling(6,min_periods=6).count().eq(6)
    lag1=monthly_close.shift(1).where(price_window);lag6=monthly_close.shift(6).where(price_window)
    mean_volume=monthly_volume.rolling(6,min_periods=5).mean();history=complete.astype(int).cumsum()
    def align(frame):
        result=frame.reindex(periods).copy();result.index=decisions;return result
    panel=dict(close=align(monthly_close),lagged_month_close=align(lag1),lagged_six_month_close=align(lag6),mean_monthly_share_volume=align(mean_volume),complete_observed_months=align(history),selection_eligible=eligible.copy())
    return dict(panel=panel,monthly_close=monthly_close,monthly_share_volume=monthly_volume,coverage=coverage,contract='Calendar months never compressed;no missing-return zero fill. Volume may average5of6months by source rule;24complete observed months required for output,warmup applied after bins. Nominal reconstructed share volume,not turnover or original tape.')
