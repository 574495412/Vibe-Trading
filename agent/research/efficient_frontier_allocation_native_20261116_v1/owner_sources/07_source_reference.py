"""Independent active-support QP and scalar source-window audit only."""
from itertools import combinations
from math import prod,fsum
import numpy as np
import pandas as pd

def independent_window(price,events,names,decision):
    frame=price.loc[:pd.Timestamp(decision),sorted(names)].tail(253);assert len(frame)==253
    records=[];dates=[]
    for i in range(1,len(frame)):
        day=frame.index[i];values=[]
        for symbol in frame:
            a=float(frame.iloc[i-1][symbol]);b=float(frame.iloc[i][symbol])
            if not np.isfinite(a)or not np.isfinite(b)or a<=0 or b<=0 or bool(events.at[day,symbol]):break
            values.append(b/a-1.)
        if len(values)==len(frame.columns):records.append(values);dates.append(day)
    assert len(records)>=126
    return pd.DataFrame(records,index=pd.DatetimeIndex(dates),columns=frame.columns)

def reference_moments(returns):
    values=returns.to_numpy(dtype=float);n=len(values);names=returns.columns
    mu=pd.Series([prod(1+float(v)for v in values[:,j])**(252/n)-1 for j in range(len(names))],index=names)
    means=[fsum(map(float,values[:,j]))/n for j in range(len(names))]
    cov=pd.DataFrame([[fsum((float(row[j])-means[j])*(float(row[k])-means[k])for row in values)*252/(n-1)for k in range(len(names))]for j in range(len(names))],index=names,columns=names)
    return mu,cov

def reference_frontier(cov,mu=None,objective='max_sharpe'):
    names=list(cov.columns);matrix=cov.loc[names,names].to_numpy(dtype=float);matrix/=np.diag(matrix).max();n=len(names)
    a=np.ones(n)if objective=='min_volatility'else mu.reindex(names).to_numpy(dtype=float)
    if objective=='max_sharpe'and max(a)<=0:raise ValueError('No positive excess mean')
    a=a/np.abs(a).max();best=None;best_value=float('inf')
    for size in range(1,n+1):
        for subset in combinations(range(n),size):
            idx=list(subset);part=matrix[np.ix_(idx,idx)]
            z=np.linalg.solve(part,a[idx]);denom=float(a[idx]@z)
            if denom<=0:continue
            y=z/denom
            if np.any(y<=0):continue
            full=np.zeros(n);full[idx]=y;value=float(full@matrix@full)
            if value<best_value:best_value=value;best=full
    assert best is not None
    gradient=matrix@best-best_value*a;active=best>0
    violation=max(np.abs(gradient[active]).max(),max(0,-gradient[~active].min())if(~active).any()else 0)
    assert violation/max(1,np.abs(matrix@best).max(),np.abs(best_value*a).max())<1e-8
    return pd.Series(best/best.sum(),index=names)

def source_weights(returns,objective):
    mu,cov=reference_moments(returns)
    return reference_frontier(cov,mu,objective)
