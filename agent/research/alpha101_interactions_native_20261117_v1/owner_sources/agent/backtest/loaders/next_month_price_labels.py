"""Native next-XNYS-month-end labels from nominal price endpoints only."""
import numpy as np
import pandas as pd
import exchange_calendars as xcals

def next_month_price_returns(close,decisions,*,event_mask):
    """Exclude cash distributions; retain unknowns and censor action crossings.

    Caller owns nominal price units, security continuity and event completeness.
    event_mask represents known nonordinary events, not cash dividends. Labels
    are future outcomes, never inputs available to a historical decision.
    """
    if not isinstance(close,pd.DataFrame):raise ValueError('Price panel required')
    index=close.index;columns=close.columns
    if (not isinstance(index,pd.DatetimeIndex)or index.empty or index.tz is not None
        or not index.is_unique or not index.is_monotonic_increasing
        or not index.equals(index.normalize())or not columns.is_unique):
        raise ValueError('Unique ordered local price session axes required')
    if (not isinstance(event_mask,pd.DataFrame)or not event_mask.index.equals(index)
        or not event_mask.columns.equals(columns)or event_mask.isna().any().any()
        or not all(pd.api.types.is_bool_dtype(t)for t in event_mask.dtypes)):
        raise ValueError('Aligned known Boolean event mask required')
    if (not isinstance(decisions,pd.DatetimeIndex)or decisions.empty or decisions.tz is not None
        or not decisions.is_unique or not decisions.is_monotonic_increasing or not decisions.isin(index).all()):
        raise ValueError('Ordered observed local month-end decisions required')
    start=index[0].to_period('M').start_time-pd.Timedelta(days=7)
    end=(index[-1].to_period('M')+1).end_time.normalize()+pd.Timedelta(days=7)
    cal=xcals.get_calendar('XNYS',start=start,end=end)
    if not index.equals(cal.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    output=pd.DataFrame(np.nan,index=decisions,columns=columns);windows=[]
    for day in decisions:
        month=day.to_period('M')
        if day!=cal.sessions_in_range(month.start_time,month.end_time.normalize())[-1]:
            raise ValueError('Completed XNYS month end required')
        following=month+1;last=cal.sessions_in_range(following.start_time,following.end_time.normalize())[-1]
        future=cal.sessions_in_range(day,last)[1:]
        row=dict(decision=str(day.date()),end=str(last.date()),sessions=len(future),accepted=0)
        if last>index[-1]:windows.append(row);continue
        prices=close.loc[pd.DatetimeIndex([day]).append(future)].astype(float)
        good=(np.isfinite(prices)&prices.gt(0)).all()&~event_mask.loc[future].any()
        output.loc[day]=(prices.iloc[-1]/prices.iloc[0]-1).where(good)
        row['accepted']=int(output.loc[day].notna().sum());windows.append(row)
    return dict(returns=output,windows=windows,return_basis='nominal_price_return_excluding_all_cash_dividends')


def session_horizon_price_returns(close,decisions,*,event_mask,horizon):
    """Exact close[t+h]/close[t]-1 labels; caller must keep them out of inputs."""
    from backtest.loaders.cboe_vix import _calendar
    if type(horizon)is not int or horizon<1:raise ValueError('Positive integer session horizon required')
    cal=_calendar(close.index)
    if(not close.columns.is_unique or not event_mask.index.equals(close.index)
       or not event_mask.columns.equals(close.columns)or event_mask.isna().any().any()
       or not all(pd.api.types.is_bool_dtype(d)for d in event_mask.dtypes)):
        raise ValueError('Exact known boolean event axes required')
    if(not isinstance(decisions,pd.DatetimeIndex)or decisions.empty or not decisions.is_unique
       or not decisions.is_monotonic_increasing or not decisions.isin(close.index).all()):
        raise ValueError('Observed ordered decision session labels required')
    output=pd.DataFrame(np.nan,index=decisions,columns=close.columns);windows=[]
    for day in decisions:
        position=close.index.get_loc(day);end_position=position+horizon
        row=dict(decision=str(day.date()),end=None,sessions=horizon,accepted=0)
        if end_position>=len(close):windows.append(row);continue
        days=close.index[position:end_position+1];values=close.loc[days].astype(float)
        good=(np.isfinite(values)&values.gt(0)).all()&~event_mask.loc[days[1:]].any()
        output.loc[day]=(values.iloc[-1]/values.iloc[0]-1).where(good)
        row.update(end=str(days[-1].date()),accepted=int(output.loc[day].notna().sum()));windows.append(row)
    return dict(returns=output,windows=windows,return_basis='price_return_excluding_all_cash_dividends',horizon=horizon)


def calendar_month_price_returns(close,decisions,*,event_mask,horizon_months):
    """Exact future calendar-month-end labels;overlapping rows are not funds."""
    if type(horizon_months)is not int or horizon_months<1:raise ValueError('Positive calendar-month horizon required')
    original=next_month_price_returns(close,decisions,event_mask=event_mask)
    if horizon_months==1:return original
    cal=xcals.get_calendar('XNYS',start=close.index[0].to_period('M').start_time-pd.Timedelta(days=7),
        end=(close.index[-1].to_period('M')+horizon_months).end_time.normalize()+pd.Timedelta(days=7))
    output=pd.DataFrame(np.nan,index=decisions,columns=close.columns);windows=[]
    for day in decisions:
        end_month=day.to_period('M')+horizon_months
        last=cal.sessions_in_range(end_month.start_time,end_month.end_time.normalize())[-1]
        future=cal.sessions_in_range(day,last)[1:]
        record=dict(decision=str(day.date()),end=str(last.date()),sessions=len(future),accepted=0,mature=bool(last<=close.index[-1]))
        if record['mature']:
            values=close.loc[pd.DatetimeIndex([day]).append(future)].astype(float)
            good=(np.isfinite(values)&values.gt(0)).all()&~event_mask.loc[future].any()
            output.loc[day]=(values.iloc[-1]/values.iloc[0]-1).where(good);record['accepted']=int(output.loc[day].notna().sum())
        windows.append(record)
    return dict(returns=output,windows=windows,horizon_months=horizon_months,
        return_basis='nominal_price_return_excluding_all_cash_dividends',overlapping_observations_are_not_account_returns=True)
