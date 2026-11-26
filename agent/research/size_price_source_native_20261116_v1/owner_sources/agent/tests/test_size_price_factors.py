"""Source directions,nominal units and missing input behavior through Registry."""
import math
import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry,SkipAlpha


@pytest.mark.parametrize('factor,key',[
    ('core_neg_log_reported_market_proxy','fund:reported_market_proxy'),
    ('core_neg_log_nominal_price','close')])
def test_source_log_direction_and_common_currency_scale(factor,key):
    frame=pd.DataFrame([[1.,10.,100.]]*4,index=pd.date_range('2023-03-31',periods=4,freq='ME'),columns=list('ABC'))
    r=Registry();a=r.compute(factor,{key:frame});b=r.compute(factor,{key:frame*1000})
    np.testing.assert_allclose(a.to_numpy(),np.tile([0.,-math.log(10),-math.log(100)],(4,1)),atol=1e-14)
    np.testing.assert_allclose(b.to_numpy(),a.to_numpy()-math.log(1000),atol=1e-14)
    assert a.iloc[0].rank().to_list()==[3.,2.,1.]


@pytest.mark.parametrize('factor,key',[
    ('core_neg_log_reported_market_proxy','fund:reported_market_proxy'),
    ('core_neg_log_nominal_price','close')])
@pytest.mark.parametrize('bad',[0.,np.nan,np.inf])
def test_nonfinite_and_zero_inputs_not_zero_scores(factor,key,bad):
    frame=pd.DataFrame(10.,index=pd.date_range('2023-03-31',periods=4,freq='ME'),columns=list('ABC'))
    frame.iloc[1,1]=bad
    value=Registry().compute(factor,{key:frame})
    assert pd.isna(value.iloc[1,1])and value.iloc[0,1]==pytest.approx(-math.log(10))


def test_source_signed_price_abs_and_positive_market_cap_are_distinct():
    frame=pd.DataFrame([[10.,-10.,100.]]*4,index=pd.date_range('2023-03-31',periods=4,freq='ME'),columns=list('ABC'))
    r=Registry();price=r.compute('core_neg_log_nominal_price',{'close':frame})
    size=r.compute('core_neg_log_reported_market_proxy',{'fund:reported_market_proxy':frame})
    assert price.iloc[0,0]==price.iloc[0,1]and pd.isna(size.iloc[0,1])
    with pytest.raises(SkipAlpha):r.compute('core_neg_log_reported_market_proxy',{'close':frame})
