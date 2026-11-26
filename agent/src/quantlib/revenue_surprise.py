"""Independent source monthly drift-adjusted surprise arithmetic."""
import numpy as np
import pandas as pd


def monthly_revenue_surprise(snapshot):
    if not isinstance(snapshot.index,pd.DatetimeIndex) or not snapshot.index.is_unique or not snapshot.index.is_monotonic_increasing:raise ValueError('Unique ordered monthly grid required')
    periods=snapshot.index.to_period('M')
    if not periods.is_unique or not np.all(np.diff(periods.asi8)==1):raise ValueError('Complete consecutive calendar-month grid required')
    growth=snapshot-snapshot.shift(12)
    def lagged(frame):return [frame.shift(3*j) for j in range(1,9)]
    changes=np.stack([f.to_numpy(dtype=float) for f in lagged(growth)])
    count=np.isfinite(changes).sum(axis=0)
    drift=np.nansum(changes,axis=0)/np.where(count>0,count,np.nan)
    innovation=growth-pd.DataFrame(drift,index=snapshot.index,columns=snapshot.columns)
    prior=np.stack([f.to_numpy(dtype=float) for f in lagged(innovation)])
    n=np.isfinite(prior).sum(axis=0);mean=np.nansum(prior,axis=0)/np.where(n>0,n,np.nan)
    variance=np.nansum((prior-mean)**2,axis=0)/np.where(n>1,n-1,np.nan)
    sd=pd.DataFrame(np.sqrt(variance),index=snapshot.index,columns=snapshot.columns)
    return (innovation/sd.where(sd>1e-8)).replace([np.inf,-np.inf],np.nan)
