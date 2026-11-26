"""Independent adjacent log data,pairwise scalar moments and full face-QP audit."""
from math import log, fsum
import numpy as np
import pandas as pd


def independent_window(price, events, names, decision):
    history=price.loc[:pd.Timestamp(decision),sorted(names)]
    a=history.to_numpy(dtype=float);flags=events.loc[history.index,history.columns].to_numpy()
    result=np.full(a.shape,np.nan)
    for i in range(1,len(a)):
        for j in range(a.shape[1]):
            if (np.isfinite(a[i,j])and np.isfinite(a[i-1,j])and a[i,j]>0 and a[i-1,j]>0 and not flags[i,j]):
                result[i,j]=log(float(a[i,j])/float(a[i-1,j]))
    return pd.DataFrame(result,index=history.index,columns=history.columns)


def independent_reference(names,held,opens):
    # Used solely to cross-check detached funded state;gamma0 ignores last_b.
    names=sorted(names);values=[float(held.get(s,0.))*float(opens[s])if held.get(s,0.)>0 else 0. for s in names]
    total=fsum(values)
    return pd.Series([v/total for v in values]if total>0 else[1/len(names)]*len(names),index=names)


def source_moments(frame):
    a=frame.to_numpy(dtype=float);n=a.shape[1];means=[];matrix=np.empty((n,n))
    for j in range(n):
        v=a[np.isfinite(a[:,j]),j];assert len(v)>=50
        means.append(fsum(float(x)for x in v)/len(v))
        for k in range(n):
            selected=np.isfinite(a[:,j])&np.isfinite(a[:,k]);x,y=a[selected,j],a[selected,k]
            assert len(x)>=50
            mx,my=fsum(float(v)for v in x)/len(x),fsum(float(v)for v in y)/len(y)
            matrix[j,k]=fsum((float(u)-mx)*(float(v)-my)for u,v in zip(x,y,strict=True))/(len(x)-1)
    assert (np.diag(matrix)>=1e-8).all()
    return pd.Series(means,index=frame.columns),pd.DataFrame(matrix,index=frame.columns,columns=frame.columns)


def source_qp(mu,cov):
    a=cov.to_numpy(dtype=float);m=mu.to_numpy(dtype=float);n=len(m);best=None;objective=float('inf')
    for bitset in range(1,1<<n):
        s=[j for j in range(n)if bitset&(1<<j)]
        matrix=np.block([[2*a[np.ix_(s,s)],np.ones((len(s),1))],[np.ones((1,len(s))),np.zeros((1,1))]])
        try:solution=np.linalg.solve(matrix,np.r_[m[s],1.])[:-1]
        except np.linalg.LinAlgError:continue
        if (solution<0).any():continue
        w=np.zeros(n);w[s]=solution
        value=float(w@a@w-m@w)
        if value<objective:best,objective=w,value
    assert best is not None and abs(best.sum()-1)<1e-10
    return pd.Series(best,index=mu.index)


def source_weights(log_returns,reference=None):
    # Sourcegamma0 has no held-weight term;reference is intentionally unused.
    return source_qp(*source_moments(log_returns))
