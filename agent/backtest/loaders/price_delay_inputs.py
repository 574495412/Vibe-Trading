"""Annual daily market-delay moments for native factor research.

Independent implementation of nested OLS algebra. Inputs are source-conditioned
returns, not proof of CRSP identity, historic vintages or executable returns.
"""
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def annual_price_delay(stock_returns, market_excess, risk_free, decisions):
    """July-June fits, first usable in July, held until the next July.

    Require a complete supplied market grid for the annual window and the same
    observations in both nested fits. Four lags are prior market *sessions*,
    never calendar-day shifts. Missing current annual estimates invalidate
    older ones; no indefinite carry or partial-window row dropping.
    """
    index=stock_returns.index
    if (not isinstance(index,pd.DatetimeIndex) or index.tz is not None
            or not index.is_unique or not index.is_monotonic_increasing
            or not stock_returns.columns.is_unique
            or not market_excess.index.equals(index) or not risk_free.index.equals(index)):
        raise ValueError('Aligned unique ordered daily return axes required')
    if (not isinstance(decisions,pd.DatetimeIndex) or not decisions.is_unique
            or not decisions.is_monotonic_increasing or not decisions.isin(index).all()):
        raise ValueError('Ordered observed decision sessions required')
    x=pd.concat([market_excess.shift(lag) for lag in range(5)],axis=1)
    restricted=pd.DataFrame(np.nan,index=decisions,columns=stock_returns.columns)
    full=restricted.copy();coverage=[];fits={}
    years=sorted({d.year if d.month>=7 else d.year-1 for d in decisions})
    if stock_returns.empty or not years:
        raise ValueError('Nonempty return history and decisions required')
    cal=xcals.get_calendar('XNYS',start=min(index[0],pd.Timestamp(years[0]-1,7,1))-pd.Timedelta(days=7),
        end=max(index[-1],pd.Timestamp(years[-1],6,30))+pd.Timedelta(days=7))
    if not index.equals(cal.sessions_in_range(index[0],index[-1])):
        raise ValueError('Complete XNYS session grid required')
    for year in years:
        start=pd.Timestamp(year-1,7,1);end=pd.Timestamp(year,6,30)
        rows=(index>=start)&(index<=end)
        xx=x.loc[rows].to_numpy(dtype=float)
        yy=stock_returns.loc[rows].sub(risk_free.loc[rows],axis=0).to_numpy(dtype=float)
        out0=np.full(stock_returns.shape[1],np.nan);out1=out0.copy()
        valid=np.isfinite(yy).all(axis=0);status='ok'
        # Avoid accepting an accidentally truncated first annual window.
        complete_span=index[rows].equals(cal.sessions_in_range(start,end))
        if not complete_span or len(xx)<26:status='incomplete_annual_span'
        elif not np.isfinite(xx).all():status='missing_market_session'
        else:
            unrestricted=np.column_stack([np.ones(len(xx)),xx])
            simple=unrestricted[:,:2]
            if np.linalg.matrix_rank(unrestricted)!=6 or np.linalg.cond(unrestricted)>1e10:
                status='singular_market_design'
        if status=='ok' and valid.any():
            values=yy[:,valid];centered=values-values.mean(axis=0)
            sst=np.square(centered).sum(axis=0)
            r0=1-np.square(values-simple@np.linalg.lstsq(simple,values,rcond=None)[0]).sum(axis=0)/np.where(sst>1e-24,sst,np.nan)
            r1=1-np.square(values-unrestricted@np.linalg.lstsq(unrestricted,values,rcond=None)[0]).sum(axis=0)/np.where(sst>1e-24,sst,np.nan)
            tol=64*np.finfo(float).eps
            good=np.isfinite(r0)&np.isfinite(r1)&(r0>=-tol)&(r1>1e-12)&(r1<=1+tol)&(r0<=r1+tol)
            out0[valid]=np.where(good,np.maximum(0,r0),np.nan)
            out1[valid]=np.where(good,np.minimum(1,r1),np.nan)
        fits[year]=(out0,out1)
        coverage.append(dict(fit_year=year,start=str(start.date()),end=str(end.date()),available_month=f'{year}-07',sessions=len(xx),
            status=status,complete_stock_columns=int(valid.sum()),accepted_columns=int(np.isfinite(out1).sum())))
    for day in decisions:
        year=day.year if day.month>=7 else day.year-1
        restricted.loc[day],full.loc[day]=fits[year]
    return dict(restricted=restricted,full=full,coverage=coverage)
