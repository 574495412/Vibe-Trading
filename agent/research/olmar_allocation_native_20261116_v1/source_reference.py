"""Independent scalar source arithmetic and bisection projection for audit."""
from math import fsum
import numpy as np
import pandas as pd
from scipy.optimize import bisect


def independent_window(price,events,names,decision):
    frame=price.loc[:pd.Timestamp(decision),sorted(names)].tail(6)
    assert len(frame)==6
    selected=frame.iloc[1:]
    for day in selected.index:
        for name in selected:
            value=float(selected.at[day,name])
            assert np.isfinite(value)and value>0 and not bool(events.at[day,name])
    return selected


def independent_reference(names,held,opens):
    names=sorted(names);values=[]
    for name in names:
        quantity=float(held.get(name,0.));quote=opens.get(name)
        assert quantity>=0 and np.isfinite(quantity)
        if quantity>0:assert quote is not None and np.isfinite(quote)and quote>0
        values.append(quantity*quote if quantity>0 else 0.)
    mass=fsum(values)
    return pd.Series([v/mass for v in values]if mass>0 else[1/len(names)]*len(names),index=names)


def source_weights(prices,reference,epsilon=10.):
    names=list(prices.columns);n=len(names)
    prediction=[fsum(float(prices.at[d,s])for d in prices.index)/len(prices)/float(prices.iloc[-1][s])for s in names]
    center=fsum(prediction)/n;deviation=[x-center for x in prediction]
    denominator=fsum(x*x for x in deviation)
    step=max(0.,(epsilon-fsum(float(reference[s])*x for s,x in zip(names,prediction,strict=True)))/denominator)if denominator else 0.
    raw=[float(reference[s])+step*d for s,d in zip(names,deviation,strict=True)]
    top=max(raw);shifted=[x-top for x in raw]
    def mass(theta):return fsum(max(0.,x-theta)for x in shifted)-1.
    theta=bisect(mass,-1.,0.,xtol=5e-15)
    return pd.Series([max(0.,x-theta)for x in shifted],index=names)
