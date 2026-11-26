"""Monthly trading-activity variability; no ranking or account simulation.

Mathematical source adaptation, not imported OpenSourceAP GPL code. Complete
calendar months preserve gaps; SD skips unknown observations by source rule.
"""
import numpy as np
import pandas as pd

def volume_variability(volume):
    if (not isinstance(volume,pd.DataFrame)or volume.empty
        or not isinstance(volume.index,pd.DatetimeIndex)or volume.index.tz is not None
        or not volume.index.is_unique or not volume.index.is_monotonic_increasing
        or not volume.columns.is_unique):
        raise ValueError('Unique ordered naive monthly share-volume panel required')
    months=volume.index.to_period('M')
    if not months.equals(pd.period_range(months[0],months[-1],freq='M')):
        raise ValueError('Complete calendar-month grid required;no compression')
    values=volume.to_numpy(dtype=float)
    if np.isinf(values).any()or (np.isfinite(values)&(values<0)).any():
        raise ValueError('Nonnegative share volume or explicit NaN required')
    sd=np.full(values.shape,np.nan);count=np.zeros(values.shape,dtype=int)
    for end in range(len(volume)):
        for column in range(values.shape[1]):
            x=np.ascontiguousarray(values[max(0,end-35):end+1,column]);x=x[np.isfinite(x)]
            count[end,column]=len(x)
            if len(x)>=24:sd[end,column]=np.std(x,ddof=1)
    return dict(sd=pd.DataFrame(sd,index=volume.index,columns=volume.columns),
                finite_months=pd.DataFrame(count,index=volume.index,columns=volume.columns))

def negative_monthly_volume_sd(panel):
    return -volume_variability(panel['volume'])['sd']
