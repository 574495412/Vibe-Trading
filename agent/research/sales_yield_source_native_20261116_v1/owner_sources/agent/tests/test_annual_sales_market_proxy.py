"""Source ratio, observed zeros and proxy input boundaries through Registry."""
from decimal import Decimal
import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry, SkipAlpha


def test_source_signed_sales_and_positive_market_proxy():
    index=pd.date_range('2023-03-31',periods=4,freq='ME')
    sales=pd.DataFrame([[100.,0.,-20.]]*4,index=index,columns=list('ABC'))
    cap=pd.DataFrame([[40.,25.,10.]]*4,index=index,columns=sales.columns)
    result=Registry().compute('core_annual_sales_market_proxy',{'fund:annual_sales':sales,'fund:reported_market_proxy':cap})
    expected=[float(Decimal(a)/Decimal(b)) for a,b in [('100','40'),('0','25'),('-20','10')]]
    np.testing.assert_array_equal(result.to_numpy(),np.tile(expected,(4,1)))


@pytest.mark.parametrize('bad',[0.,-1.,np.inf])
def test_nonpositive_or_nonfinite_proxy_never_divided(bad):
    index=pd.date_range('2023-03-31',periods=4,freq='ME')
    a=pd.DataFrame(100.,index=index,columns=list('ABC'))
    b=a*0+50.;b.iloc[1,1]=bad
    result=Registry().compute('core_annual_sales_market_proxy',{'fund:annual_sales':a,'fund:reported_market_proxy':b})
    assert pd.isna(result.iloc[1,1]) and result.iloc[0,1]==2.


def test_missing_latest_sales_not_imputed_and_future_does_not_change_past():
    index=pd.date_range('2023-03-31',periods=4,freq='ME')
    sales=pd.DataFrame(100.,index=index,columns=list('ABC'));sales.iloc[1,1]=np.nan
    cap=sales*0+50.;mapping={'fund:annual_sales':sales,'fund:reported_market_proxy':cap}
    r=Registry();a=r.compute('core_annual_sales_market_proxy',mapping)
    assert pd.isna(a.iloc[1,1]) and a.iloc[2,1]==2.
    changed={k:v.copy() for k,v in mapping.items()};changed['fund:annual_sales'].iloc[3]*=17
    b=r.compute('core_annual_sales_market_proxy',changed)
    pd.testing.assert_frame_equal(a.iloc[:3],b.iloc[:3],check_exact=True)


def test_missing_input_is_not_silently_satisfied_by_ps_multiple():
    f=pd.DataFrame([[2.]*3]*4,index=pd.date_range('2023-03-31',periods=4,freq='ME'))
    with pytest.raises(SkipAlpha, match='missing required columns'):
        Registry().compute('core_annual_sales_market_proxy',{'val:ps_ttm':f})
