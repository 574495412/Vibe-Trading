"""Local source-bound lead-lag graph and cluster forecasting implementation.

Bennett/Cucuringu/Reinert2022,mlj-lead-lag15b3fb6 (MIT). Technical source
differences are explicit in the study protocol. No account/NAV simulation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans


def distance_lead_lag_matrix(returns, max_lag=5):
    """Source biased distance-correlation CCF-AUC,with bounded dense kernels."""
    x=np.asarray(returns,dtype=float)
    if x.ndim!=2 or len(x)<=max_lag or not np.isfinite(x).all():
        raise ValueError('Complete finite time-by-stock returns required')
    if isinstance(max_lag,bool) or not isinstance(max_lag,int) or max_lag<1:
        raise ValueError('Positive integer maximum lag required')
    # Each p-by-(n*n) matrix holds centered univariate distances. The matrix
    # product computes all pair covariances at once,not one Python loop/pair.
    def kernel(values):
        values=values.T
        d=np.abs(values[:,:,None]-values[:,None,:])
        row=d.mean(axis=2,keepdims=True)
        overall=row.mean(axis=1,keepdims=True)
        d-=row;d-=row.transpose(0,2,1);d+=overall
        flat=d.reshape(len(values),-1)
        norms=np.einsum('ij,ij->i',flat,flat)
        return flat,norms
    auc=np.zeros((x.shape[1],x.shape[1]))
    for lag in range(1,max_lag+1):
        left,lvar=kernel(x[:-lag]);right,rvar=kernel(x[lag:])
        covariance=left@right.T
        denominator=np.sqrt(lvar[:,None]*rvar[None,:])
        ratio=np.divide(covariance,denominator,out=np.zeros_like(covariance),where=denominator>0)
        # Tiny negative covariances are floating error; dcor clips them too.
        auc+=np.sqrt(np.clip(ratio,0.,1.))
    total=auc+auc.T
    skew=np.divide(np.maximum(auc,auc.T),total,out=np.zeros_like(auc),where=total>0)*np.sign(auc-auc.T)
    np.fill_diagonal(skew,0.)
    if not np.isfinite(skew).all() or not np.allclose(skew,-skew.T,atol=1e-12):
        raise ValueError('Finite skew-symmetric lead-lag matrix required')
    return skew


def rw_projection(skew, clusters=10):
    """Solve D^-1 H by Hermitian similarity;do not call eigh on D^-1 H."""
    h=1j*np.asarray(skew,dtype=float)
    if (h.ndim!=2 or h.shape[0]!=h.shape[1] or len(h)<clusters
            or not np.isfinite(h).all() or not np.allclose(h,h.conj().T,atol=1e-12)):
        raise ValueError('Finite skew matrix with enough nodes required')
    degree=np.abs(h).sum(axis=1)
    positive=degree[degree>0]
    if not len(positive):raise ValueError('No directed relationship for clustering')
    degree=np.where(degree>0,degree,positive.min())
    scale=1/np.sqrt(degree)
    similar=scale[:,None]*h*scale[None,:]
    values,vectors=np.linalg.eigh(similar)
    count=clusters-clusters%2
    chosen=np.argsort(np.abs(values),kind='stable')[-count:]
    right=scale[:,None]*vectors[:,chosen]
    right/=np.sqrt(np.sum(np.abs(right)**2,axis=0,keepdims=True))
    residual=float(np.max(np.abs((h/degree[:,None])@right-right*values[chosen])))
    if residual>1e-8:raise ValueError('Random-walk eigenvector residual failed')
    return np.real(right@right.conj().T),values,residual


class LeadLagClusterModel:
    def __init__(self,clusters=10,seed=0):
        self.clusters=clusters;self.seed=seed

    def fit(self,returns):
        if (not isinstance(returns,pd.DataFrame) or len(returns)!=252
                or not returns.index.is_unique or not returns.index.is_monotonic_increasing
                or not returns.columns.is_unique or returns.isna().any().any()):
            raise ValueError('Exactly252complete ordered daily return rows required')
        self.symbols=list(returns.columns)
        self.skew=distance_lead_lag_matrix(returns.to_numpy(),5)
        projection,self.eigenvalues,self.eigen_residual=rw_projection(self.skew,self.clusters)
        labels=KMeans(n_clusters=self.clusters,n_init=200,max_iter=6000,random_state=self.seed).fit_predict(projection)
        if len(set(labels))!=self.clusters:raise ValueError('Source cluster count not reached')
        leadingness=self.skew.sum(axis=1)
        order=sorted(set(labels),key=lambda c:(-leadingness[labels==c].mean(),c))
        remap={c:i for i,c in enumerate(order)}
        self.labels=np.array([remap[c] for c in labels],dtype=int)
        series=pd.DataFrame({c:returns.iloc[:,self.labels==c].mean(axis=1) for c in range(self.clusters)})
        self.flow=np.zeros((self.clusters,self.clusters))
        for i in range(self.clusters):
            for j in range(self.clusters):
                if i!=j:self.flow[i,j]=self.skew[np.ix_(self.labels==i,self.labels==j)].mean()
        positive=self.flow[self.flow>0]
        if not len(positive):raise ValueError('No positive intercluster flow')
        threshold=np.quantile(positive,.9)
        self.edges=(self.flow>threshold).astype(float)
        train=series.iloc[-250:]
        x=train.ewm(span=4,adjust=True,min_periods=0).mean().shift(1).fillna(0.).to_numpy()
        y=train.to_numpy()
        denominator=np.sum(x*x,axis=0)
        self.theta=np.divide(x.T@y,denominator[:,None],out=np.zeros((self.clusters,self.clusters)),where=denominator[:,None]>0)
        self.training_cluster_returns=train.to_numpy()
        return self

    def predict(self,recent):
        if (not isinstance(recent,pd.DataFrame) or len(recent)!=5
                or list(recent.columns)!=self.symbols):
            raise ValueError('Exact fitted symbols and five completed return rows required')
        cluster={}
        for c in range(self.clusters):
            raw=recent.iloc[:,self.labels==c]
            # A missing source member invalidates this leading-cluster input.
            cluster[c]=raw.mean(axis=1) if np.isfinite(raw.to_numpy()).all() else pd.Series(np.nan,index=recent.index)
        smooth=pd.DataFrame(cluster).ewm(span=4,adjust=True,min_periods=0).mean().iloc[-1].to_numpy()
        forecast=np.zeros(self.clusters)
        for target in range(self.clusters):
            leaders=np.flatnonzero(self.edges[:,target])
            if len(leaders):
                forecast[target]=(np.dot(self.theta[leaders,target],smooth[leaders])/self.clusters
                                  if np.isfinite(smooth[leaders]).all() else np.nan)
        result=pd.Series(np.sign(forecast[self.labels]),index=self.symbols,dtype=float)
        return result,pd.Series(forecast,index=range(self.clusters))
