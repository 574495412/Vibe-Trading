"""Complete monthly, one-month-lagged FF3 research inputs; no account simulator.

Publisher vintage and factor publication clocks remain separate evidence from
calendar alignment. This adapter does not certify a historically released feed.
"""
from pathlib import Path
import io
import re
import zipfile
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def read_french_monthly(path, *, expected_vintage='202609'):
    """Parse percent monthly FF3/RF rows, excluding annual rows and sentinels."""
    with zipfile.ZipFile(Path(path)) as archive:
        if archive.namelist()!=['F-F_Research_Data_Factors.csv']:
            raise ValueError('Unexpected French FF3 archive members')
        text=archive.read(archive.namelist()[0]).decode('utf-8-sig')
    if f'created using the {expected_vintage} CRSP database' not in text:
        raise ValueError('French monthly source vintage mismatch')
    lines=[line for line in text.splitlines() if re.match(r'^\s*\d{6},',line)]
    if not lines or any(len(line.split(','))!=5 for line in lines):
        raise ValueError('Malformed or absent monthly FF3 rows')
    data=pd.read_csv(io.StringIO('month,Mkt-RF,SMB,HML,RF\n'+'\n'.join(lines)),index_col=0)
    data.index=pd.PeriodIndex(data.index.astype(str),freq='M',name='month')
    if not data.index.is_unique or not data.index.is_monotonic_increasing:
        raise ValueError('Duplicate or unsorted French month')
    data=data.astype(float).mask(lambda f:f.isin([-99.99,-999.] )|~np.isfinite(f))/100
    return data


def prepare_monthly_ff3_inputs(close, french, *, nonordinary_actions=()):
    """Require every XNYS session, aggregate without fill, and lag returns one month.

``close`` is a current-vintage total-return-compatible research price panel.
Any missing daily return or designated nonordinary action invalidates that
asset's complete month. A raw calendar gap rejects rather than compressing time.
The caller must separately establish the suitability of the price units and the
historical availability/revision assumptions for all inputs.
    """
    if (not isinstance(close,pd.DataFrame) or not isinstance(close.index,pd.DatetimeIndex)
            or close.empty or close.index.tz is not None or not close.index.is_unique
            or not close.index.is_monotonic_increasing or not close.columns.is_unique):
        raise ValueError('Require nonempty sorted unique naive daily close panel')
    first,last=close.index[0].to_period('M'),close.index[-1].to_period('M')
    calendar=xcals.get_calendar('XNYS',start=str((first.start_time-pd.Timedelta(days=7)).date()),end=str((last.end_time+pd.Timedelta(days=7)).date()))
    sessions=calendar.sessions_in_range(first.start_time.normalize(),last.end_time.normalize())
    if not close.index.equals(sessions):
        raise ValueError('Require complete first-to-last calendar-month XNYS session grid')
    if (not isinstance(french.index,pd.PeriodIndex) or french.index.freqstr!='M'
            or not french.index.is_unique or not french.index.is_monotonic_increasing
            or not {'Mkt-RF','SMB','HML','RF'}<=set(french)):
        raise ValueError('French FF3 requires unique ordered monthly PeriodIndex and four fields')
    prices=close.astype(float).where(lambda f:np.isfinite(f)&f.gt(0))
    daily=prices.pct_change(fill_method=None)
    periods=prices.index.to_period('M');monthly={};month_closes={}
    for period,group in daily.groupby(periods):
        monthly[period]=(1+group).prod(min_count=len(group))-1
        # iloc preserves an invalid terminal quote; last() would fill it.
        month_closes[period]=prices.loc[periods==period].iloc[-1]
    returns=pd.DataFrame(monthly).T;monthly_close=pd.DataFrame(month_closes).T;masked=[]
    for event in nonordinary_actions:
        symbol=event['symbol'];period=pd.Timestamp(event['date']).to_period('M')
        if event['kind']!='dividend' and symbol in returns and period in returns.index:
            returns.loc[period,symbol]=np.nan;masked.append(dict(symbol=symbol,month=str(period),kind=event['kind']))
    ff=french.reindex(returns.index)
    axis=returns.index.to_timestamp(how='end').normalize();columns=returns.columns
    def panel(frame):
        frame=frame.copy();frame.index=axis;return frame
    def broadcast(series):
        return panel(pd.DataFrame({symbol:series for symbol in columns}))
    inputs={
        'close':panel(monthly_close),
        'prior_month_excess_return':panel(returns.sub(ff['RF'],axis=0).shift(1)),
        'prior_month_mktrf':broadcast(ff['Mkt-RF'].shift(1)),
        'prior_month_smb':broadcast(ff['SMB'].shift(1)),
        'prior_month_hml':broadcast(ff['HML'].shift(1)),
    }
    return inputs,panel(returns),dict(months=len(returns),first=str(first),last=str(last),one_month_lag=True,missing_monthly_return_cells=int(returns.isna().sum().sum()),masked_nonordinary_actions=masked,historical_feed_availability_certified=False)
