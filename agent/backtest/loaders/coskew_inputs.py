"""Source-conditioned trailing-year daily coskewness moments for Registry.

Independent moment algebra, not execution returns or CRSP replication.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def trailing_coskewness(stock_returns, market_excess, risk_free, decisions):
    """Completed current month plus eleven prior calendar months, no carry.

    Transform both legs to log excess returns: log(1+stock)-log(1+RF),
    log(1+MktRF+RF)-log(1+RF). Demean on exactly the same sessions.
    Require all scheduled XNYS observations, rather than source's <=5 holes.
    A valid decision is the final session of its complete calendar month.
    """
    index=stock_returns.index
    if (stock_returns.empty or not isinstance(index,pd.DatetimeIndex) or index.tz is not None
            or not index.is_unique or not index.is_monotonic_increasing
            or not stock_returns.columns.is_unique
            or not market_excess.index.equals(index) or not risk_free.index.equals(index)):
        raise ValueError('Aligned nonempty unique ordered daily axes required')
    if (not isinstance(decisions,pd.DatetimeIndex) or not len(decisions) or not decisions.is_unique
            or not decisions.is_monotonic_increasing or not decisions.isin(index).all()
            or not decisions.to_period('M').is_unique):
        raise ValueError('Unique ordered observed month-end decisions required')
    cal=xcals.get_calendar('XNYS',start=min(index[0],decisions[0]-pd.DateOffset(years=1))-pd.Timedelta(days=7),
                          end=index[-1].to_period('M').end_time.normalize()+pd.Timedelta(days=7))
    if not index.equals(cal.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    for day in decisions:
        end=day.to_period('M').end_time.normalize()
        if day!=cal.sessions_in_range(day.to_period('M').start_time,end)[-1]:
            raise ValueError('Decision must close a complete calendar month')
    names=('cross','stock_second','market_second')
    result={name:pd.DataFrame(np.nan,index=decisions,columns=stock_returns.columns) for name in names}
    coverage=[]
    for day in decisions:
        month=day.to_period('M');start=(month-11).start_time;end=month.end_time.normalize()
        span=cal.sessions_in_range(start,end);mask=(index>=start)&(index<=day)
        rr=stock_returns.loc[mask].to_numpy(dtype=float)
        mm=market_excess.loc[mask].to_numpy(dtype=float)
        rf=risk_free.loc[mask].to_numpy(dtype=float)
        valid=np.isfinite(rr).all(axis=0)&(rr>-1).all(axis=0)
        status='ok';accepted=0
        if not index[mask].equals(span):status='incomplete_trailing_year'
        elif not (np.isfinite(mm).all() and np.isfinite(rf).all() and (rf>-1).all() and (mm+rf>-1).all()):
            status='invalid_market_or_RF'
        else:
            market=np.log1p(mm+rf)-np.log1p(rf)
            market-=market.mean();market_second=float(np.mean(market**2))
            if market_second<=1e-24:status='degenerate_market'
            elif valid.any():
                stock=np.log1p(rr[:,valid])-np.log1p(rf)[:,None]
                stock-=stock.mean(axis=0)
                second=np.mean(stock**2,axis=0);cross=np.mean(stock*market[:,None]**2,axis=0)
                known=np.isfinite(second)&np.isfinite(cross)&(second>1e-24)
                columns=stock_returns.columns[valid]
                result['cross'].loc[day,columns]=np.where(known,cross,np.nan)
                result['stock_second'].loc[day,columns]=np.where(known,second,np.nan)
                result['market_second'].loc[day,columns]=np.where(known,market_second,np.nan)
                accepted=int(known.sum())
        coverage.append(dict(decision=str(day.date()),start=str(start.date()),end=str(end.date()),
                             sessions=len(span),observed_sessions=int(mask.sum()),status=status,
                             complete_stock_columns=int(valid.sum()),accepted_columns=accepted))
    return dict(**result,coverage=coverage)
