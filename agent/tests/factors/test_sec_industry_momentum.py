from copy import deepcopy
from fractions import Fraction
import math

import numpy as np
import pandas as pd
import pytest

from src.factors.zoo.core.sec_industry_momentum_5m import compute


def inputs(n=10):
    index=pd.date_range('2020-01-31',periods=14,freq='ME');columns=[f'S{i}' for i in range(n)]
    r=pd.DataFrame({s:np.repeat((i+1)/100.,len(index)) for i,s in enumerate(columns)},index=index)
    return dict(close=r*0+100,monthly_total_return=r,
                industry_code=r*0+35,market_value_proxy=pd.DataFrame({s:np.repeat(float(i+1),len(index)) for i,s in enumerate(columns)},index=index))


def test_exact_five_month_cap_weighted_arithmetic_not_six_or_equal_weight():
    panel=inputs();result=compute(panel)
    expected=sum(((Fraction(100+i+1,100)**5-1)*(i+1) for i in range(10)),Fraction(0))/55
    assert result.iloc[:5].isna().all().all()
    assert result.iloc[5:].notna().all().all()
    assert result.iloc[5,0]==pytest.approx(float(expected),abs=1e-15)
    wrong_equal=sum((1+(i+1)/100)**5-1 for i in range(10))/10
    wrong_six=sum(((1+(i+1)/100)**6-1)*(i+1) for i in range(10))/55
    assert abs(result.iloc[5,0]-wrong_equal)>.01 and abs(result.iloc[5,0]-wrong_six)>.01


def test_current_and_future_returns_cannot_change_today():
    panel=inputs();base=compute(panel);changed=deepcopy(panel)
    changed['monthly_total_return'].iloc[7:]=.95
    actual=compute(changed);pd.testing.assert_frame_equal(base.iloc[:8],actual.iloc[:8])


def test_weights_are_current_not_shifted():
    panel=inputs();base=compute(panel);panel['market_value_proxy'].iloc[7,0]*=100
    changed=compute(panel)
    assert changed.iloc[7,0]!=base.iloc[7,0]
    pd.testing.assert_frame_equal(changed.drop(changed.index[7]),base.drop(base.index[7]))


def test_missing_return_invalidates_all_five_dependent_lags():
    panel=inputs(5);panel['monthly_total_return'].iloc[6,0]=np.nan
    value=compute(panel)
    assert value.iloc[6].notna().all()
    assert value.iloc[7:12].isna().all().all()
    assert value.iloc[12].notna().all()


def test_coverage_eighty_percent_and_assigned_to_missing_own_weight():
    panel=inputs();panel['market_value_proxy'].iloc[7,:2]=np.nan
    value=compute(panel);assert value.iloc[7].notna().all()
    panel['market_value_proxy'].iloc[7,2]=np.nan
    assert compute(panel).iloc[7].isna().all()


def test_minimum_five_peers_does_not_allow_four_of_five():
    panel=inputs(5);panel['market_value_proxy'].iloc[7,0]=np.nan
    assert compute(panel).iloc[7].isna().all()


def test_industry_isolation_and_no_borrowing_other_group():
    panel=inputs();panel['industry_code'].iloc[:,5:]=60
    result=compute(panel)
    assert result.iloc[7,0]!=result.iloc[7,5]
    panel['market_value_proxy'].iloc[7,0]=np.nan
    value=compute(panel);assert value.iloc[7,:5].isna().all() and value.iloc[7,5:].notna().all()


@pytest.mark.parametrize('scale',[1e-200,1e200])
def test_market_value_currency_scale_invariance(scale):
    panel=inputs();base=compute(panel);panel['market_value_proxy']*=scale
    np.testing.assert_allclose(base,compute(panel),equal_nan=True,atol=1e-15)


@pytest.mark.parametrize('bad',[0.,-1.,np.nan,np.inf,-np.inf])
def test_invalid_weights_not_zero_filled(bad):
    panel=inputs(5);panel['market_value_proxy'].iloc[7,0]=bad
    assert compute(panel).iloc[7].isna().all()


@pytest.mark.parametrize('code',[0.,100.,35.5,np.nan,np.inf])
def test_invalid_classification_unknown(code):
    panel=inputs();panel['industry_code'].iloc[7,0]=code
    assert math.isnan(compute(panel).iloc[7,0])


def test_complete_loss_return_is_valid_not_clipped():
    panel=inputs();panel['monthly_total_return'].iloc[:5,0]=-1.
    value=compute(panel)
    expected=sum((((1+(i+1)/100)**5-1)*(i+1) for i in range(1,10)))-1
    assert value.iloc[5,0]==pytest.approx(expected/55)


def test_impossible_return_is_unknown():
    panel=inputs(5);panel['monthly_total_return'].iloc[4,0]=-1.01
    assert compute(panel).iloc[5].isna().all()


@pytest.mark.parametrize('problem',['gap','duplicate_month','reversed','not_datetime','unaligned'])
def test_calendar_and_axes_not_observation_index_compression(problem):
    panel=inputs()
    if problem=='gap':panel={k:v.drop(v.index[4]) for k,v in panel.items()}
    elif problem=='duplicate_month':
        for value in panel.values():
                index=value.index.to_list();index[4]=index[3]+pd.Timedelta(hours=1);value.index=pd.DatetimeIndex(index)
    elif problem=='reversed':panel={k:v.iloc[::-1] for k,v in panel.items()}
    elif problem=='not_datetime':
        for value in panel.values():value.index=range(len(value))
    elif problem=='unaligned':panel['market_value_proxy']=panel['market_value_proxy'].iloc[::-1]
    with pytest.raises(ValueError):compute(panel)
