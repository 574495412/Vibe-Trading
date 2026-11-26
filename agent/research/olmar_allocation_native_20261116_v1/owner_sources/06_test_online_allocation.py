"""OLMAR arithmetic and global simplex-optimum boundaries."""
import numpy as np
import pandas as pd
import pytest
from scipy.optimize import minimize
from src.quantlib.online_allocation import simplex_weights,moving_average_reversion


@pytest.mark.parametrize('seed',range(5))
def test_projection_against_independent_constrained_optimizer(seed):
    y=np.random.default_rng(seed).normal(0,2,8)
    actual=simplex_weights(y)
    result=minimize(lambda w:float(np.dot(w-y,w-y)),np.ones(8)/8,
        jac=lambda w:2*(w-y),bounds=[(0,None)]*8,
        constraints=[dict(type='eq',fun=lambda w:w.sum()-1,jac=lambda w:np.ones(8))],
        method='SLSQP',options=dict(ftol=1e-13,maxiter=1000))
    assert result.success;np.testing.assert_allclose(actual,result.x,atol=1e-7)


def test_projection_translation_and_single_asset():
    np.testing.assert_array_equal(simplex_weights([10.,8.,-3.]),[1.,0.,0.])
    np.testing.assert_array_equal(simplex_weights([1e18,1e18,0.]),[.5,.5,0.])
    np.testing.assert_array_equal(simplex_weights([12.]),[1.])


def test_analytic_small_update_and_unattainable_epsilon_after_projection():
    prices=pd.DataFrame([[120.,80.],[100.,100.]],columns=['A','B'])
    b=pd.Series([.5,.5],index=prices.columns)
    weights,diag=moving_average_reversion(prices,b,epsilon=1.01)
    np.testing.assert_allclose(weights,[.55,.45],atol=1e-14)
    weights,diag=moving_average_reversion(prices,b,epsilon=10.)
    np.testing.assert_array_equal(weights,[1.,0.])
    assert not diag['epsilon_constraint_after_projection_met']
    assert diag['projected_predicted_relative']==pytest.approx(1.1)


def test_constant_prediction_keeps_funded_reference_not_uniform():
    prices=pd.DataFrame([[20.,40.]]*5,columns=['A','B'])
    b=pd.Series({'B':.8,'A':.2})
    weights,diag=moving_average_reversion(prices,b)
    np.testing.assert_allclose(weights,[.2,.8],atol=1e-15);assert diag['step_size']==0.


@pytest.mark.parametrize('bad',[0.,-1.,np.nan,np.inf])
def test_invalid_prices_not_imputed(bad):
    p=pd.DataFrame([[100.,100.]]*5,columns=['A','B']);p.iloc[1,0]=bad
    with pytest.raises(ValueError):moving_average_reversion(p,pd.Series({'A':.5,'B':.5}))


@pytest.mark.parametrize('problem',['negative','mass','labels','epsilon'])
def test_invalid_reference_or_source_parameter(problem):
    p=pd.DataFrame([[100.,100.]]*5,columns=['A','B']);b=pd.Series({'A':.5,'B':.5});epsilon=10.
    if problem=='negative':b[:]=[-.1,1.1]
    elif problem=='mass':b[:]=[.2,.3]
    elif problem=='labels':b.index=['A','C']
    else:epsilon=.9
    with pytest.raises(ValueError):moving_average_reversion(p,b,epsilon=epsilon)
