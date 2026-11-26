"""Source quadratic equality,observed log moments and no price-gap filling."""
import numpy as np
import pandas as pd
import pytest
from src.quantlib.portfolio import expanding_log_moments, long_only_log_growth
from backtest.loaders.online_allocation_inputs import expanding_log_history


def test_source_factor_two_and_unit_equality():
    c = pd.DataFrame(np.eye(2), index=['A','B'], columns=['A','B'])
    mu = pd.Series({'B':0.,'A':1.})
    w, d = long_only_log_growth(mu,c)
    np.testing.assert_allclose(w,[.75,.25],atol=1e-14)
    assert d['source_sum_equality']==1 and d['kkt_relative_error']<1e-12
    # All-negative means do not become cash:source uses equality,not a cap.
    w,_=long_only_log_growth(pd.Series({'A':-1.,'B':-2.}),c)
    np.testing.assert_allclose(w,[.75,.25],atol=1e-14)


def test_source_corner_and_equal_mean_minimum_variance():
    c = pd.DataFrame(np.diag([1.,4.]),index=['A','B'],columns=['A','B'])
    w,_=long_only_log_growth(pd.Series({'A':10.,'B':0.}),c)
    np.testing.assert_allclose(w,[1.,0.],atol=1e-14)
    w,_=long_only_log_growth(pd.Series({'A':0.,'B':0.}),c)
    np.testing.assert_allclose(w,[.8,.2],atol=1e-14)


@pytest.mark.parametrize('kind',['singular','indefinite','unknown','low_variance','labels'])
def test_no_covariance_or_asset_fallback(kind):
    c=pd.DataFrame(np.eye(2),index=['A','B'],columns=['A','B']);mu=pd.Series({'A':.1,'B':.2})
    if kind=='singular':c[:]=1.
    elif kind=='indefinite':c.iloc[0,1]=c.iloc[1,0]=2.
    elif kind=='unknown':c.iloc[0,1]=np.nan
    elif kind=='low_variance':c.iloc[0,0]=1e-9
    else:mu.index=['A','C']
    with pytest.raises(ValueError):long_only_log_growth(mu,c)


def test_pairwise_source_moments_and_minimum_without_annualization():
    rng=np.random.default_rng(5);r=pd.DataFrame(rng.normal(0,.02,(100,3)),columns=list('ABC'))
    r.iloc[0,0]=np.nan
    mu,c=expanding_log_moments(r)
    pd.testing.assert_series_equal(mu,r.mean())
    pd.testing.assert_frame_equal(c,r.cov(min_periods=50))
    with pytest.raises(ValueError):expanding_log_moments(r.iloc[:49])


def test_no_forward_fill_anchor_and_actual_future_prefix():
    days=pd.bdate_range('2024-01-02',periods=80)
    p=pd.DataFrame({'A':np.arange(80)+100.,'B':np.arange(80)+50.},index=days);e=p*0==1
    p.iloc[10,0]=np.nan;e.iloc[20,1]=True
    out=expanding_log_history(p,e,['B','A'],as_of=days[59])
    assert out.iloc[0].isna().all() and out.iloc[10:12,0].isna().all() and pd.isna(out.iloc[20,1])
    changed=p.copy();changed.loc[days[60]:]*=17
    pd.testing.assert_frame_equal(out,expanding_log_history(changed,e,['A','B'],as_of=days[59]),check_exact=True)
    pd.testing.assert_frame_equal(out,expanding_log_history(p.loc[:days[59]],e.loc[:days[59]],['A','B'],as_of=days[59]),check_exact=True)
