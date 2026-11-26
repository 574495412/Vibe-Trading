"""Analytic,global-convex and source-moment regression checks."""
import numpy as np
import pandas as pd
import pytest
from scipy.optimize import minimize
from src.quantlib.portfolio import compounded_sample_moments,long_only_frontier

def test_diagonal_minimum_variance_and_sharpe_analytical():
    cov=pd.DataFrame(np.diag([.04,.09,.16]),index=list('ABC'),columns=list('ABC'))
    mu=pd.Series([.08,.12,-.1],index=list('ABC'))
    w,d=long_only_frontier(cov,mu,objective='min_volatility')
    expected=1/np.diag(cov);expected/=expected.sum();np.testing.assert_allclose(w,expected,atol=1e-14)
    w,d=long_only_frontier(cov,mu);expected=np.array([.08/.04,.12/.09,0]);expected/=expected.sum()
    np.testing.assert_allclose(w,expected,atol=1e-14);assert d['active_assets']==2 and d['kkt_relative_error']<1e-13

@pytest.mark.parametrize('objective',['max_sharpe','min_volatility'])
@pytest.mark.parametrize('seed',range(4))
def test_independent_slsqp_convex_formulation(objective,seed):
    rng=np.random.default_rng(seed);f=rng.normal(size=(6,6));matrix=f.T@f+np.eye(6)*.3
    labels=list('ABCDEF');cov=pd.DataFrame(matrix,index=labels,columns=labels);mu=pd.Series(rng.uniform(-.1,.3,6),index=labels)
    weights,d=long_only_frontier(cov,mu,objective=objective)
    a=np.ones(6)if objective=='min_volatility'else mu.to_numpy();a/=np.abs(a).max();matrix/=np.diag(matrix).max()
    start=np.zeros(6);start[np.argmax(a)]=1/a.max()
    opt=minimize(lambda y:float(y@matrix@y),start,jac=lambda y:2*matrix@y,
        constraints=[dict(type='eq',fun=lambda y:float(a@y-1),jac=lambda y:a)],bounds=[(0,None)]*6,
        method='SLSQP',options=dict(ftol=1e-13,maxiter=2000))
    assert opt.success;expected=opt.x/opt.x.sum();np.testing.assert_allclose(weights,expected,atol=2e-7)

def test_label_alignment_and_covariance_scale_invariance():
    cov=pd.DataFrame([[.04,.01],[.01,.09]],index=['A','B'],columns=['A','B']);mu=pd.Series({'B':.15,'A':.1})
    a,_=long_only_frontier(cov,mu)
    b,_=long_only_frontier(cov.loc[['B','A'],['B','A']]*1e12,mu)
    np.testing.assert_allclose(a,b.reindex(a.index),atol=1e-14)

def test_source_compounding_and_sample_covariance():
    r=pd.DataFrame({'A':[.01,-.02,.03,.004],'B':[.02,.01,-.01,.03]})
    mu,cov=compounded_sample_moments(r)
    np.testing.assert_allclose(mu,(1+r).prod()**(252/len(r))-1,rtol=0,atol=0)
    pd.testing.assert_frame_equal(cov,r.cov()*252,check_exact=True)

@pytest.mark.parametrize('problem',['missing','minus_one','duplicate_columns','frequency'])
def test_moment_unknowns_not_filled(problem):
    r=pd.DataFrame({'A':[.01,.02,.03],'B':[.02,.01,.03]});frequency=252
    if problem=='missing':r.iloc[0,0]=np.nan
    elif problem=='minus_one':r.iloc[0,0]=-1
    elif problem=='duplicate_columns':r.columns=['A','A']
    else:frequency=True
    with pytest.raises(ValueError):compounded_sample_moments(r,frequency)

@pytest.mark.parametrize('matrix',[[[1,1],[1,1]],[[1,2],[2,1]],[[1,.1],[.2,1]],[[np.nan,0],[0,1]]])
def test_singular_indefinite_or_invalid_covariance_not_repaired(matrix):
    cov=pd.DataFrame(matrix,index=['A','B'],columns=['A','B'])
    with pytest.raises(ValueError):long_only_frontier(cov,pd.Series([.1,.2],index=['A','B']))

def test_no_positive_return_fails_source_condition_without_cash_fallback():
    cov=pd.DataFrame(np.eye(2),index=['A','B'],columns=['A','B'])
    with pytest.raises(ValueError,match='must exceed'):long_only_frontier(cov,pd.Series([-.1,0],index=['A','B']))
    w,_=long_only_frontier(cov,objective='min_volatility');np.testing.assert_array_equal(w,[.5,.5])

def test_single_asset_and_nondefault_rf():
    cov=pd.DataFrame([[.04]],index=['A'],columns=['A'])
    w,_=long_only_frontier(cov,pd.Series({'A':.1}),risk_free_rate=.02);assert w['A']==1
    with pytest.raises(ValueError):long_only_frontier(cov,pd.Series({'B':.1}))
