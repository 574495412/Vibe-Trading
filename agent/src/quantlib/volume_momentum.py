"""Independent native math for a declared momentum/share-volume characteristic.
Reference algorithm is documented separately;no upstream source/utilities copied.
"""
import numpy as np
import pandas as pd

def _bins(frame,number):
    result=pd.DataFrame(np.nan,index=frame.index,columns=frame.columns)
    for day,row in frame.iterrows():
        values=row.dropna()
        if len(values):result.loc[day,values.index]=pd.qcut(values,q=number,labels=False,duplicates='drop').astype(float)+1
    return result

def _momentum_and_warmup(panel):
    end=panel['lagged_month_close'];start=panel['lagged_six_month_close'];eligible=panel['selection_eligible'];current=panel['close']
    if eligible.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in eligible.dtypes):raise ValueError('Boolean as-of eligibility required')
    live=eligible&np.isfinite(current)&current.gt(0)
    momentum=end.div(start).sub(1).where(live&np.isfinite(end)&end.gt(0)&np.isfinite(start)&start.gt(0))
    history=panel['complete_observed_months'];warm=np.isfinite(history)&history.ge(24)&history.eq(history.round())
    return _bins(momentum,10),warm,live

def lagged_momentum_decile(panel):
    momentum,warm,_=_momentum_and_warmup(panel)
    return momentum.where(warm)

def high_share_volume_momentum(panel):
    momentum,warm,live=_momentum_and_warmup(panel)
    volume=panel['mean_monthly_share_volume'];share=_bins(volume.where(live&np.isfinite(volume)&volume.ge(0)),3)
    return momentum.where(warm&share.eq(3))
