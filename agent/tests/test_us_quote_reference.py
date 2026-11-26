"""Strict positive boundaries,tier crossing and source opt-in preservation."""
from decimal import Decimal
import math
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.us_quote_reference import USQuoteReference
from src.quantlib.turtle_system2 import system2_inputs
from tests.test_turtle_system2 import inputs

@pytest.mark.parametrize('value,side,expected',[
    (100.,'above',100.01),(100.,'below',99.99),(.001,'below',.0009),(.275,'above',.2751),
    (1.,'above',1.01),(1.,'below',.9999),(.9999,'above',1.),(1.0001,'below',1.),
    (1.0001,'above',1.01),(.99995,'above',1.),(.99995,'below',.9999),
    (.0001,'above',.0002),(.00001,'above',.0001),(Decimal('90.01666666666667'),'above',90.02),
])
def test_reference_grid_is_strict_and_price_tier_uses_order_level(value,side,expected):
    r=USQuoteReference('2024-01-10').boundary(value,side);assert r==expected
    assert r>float(value)if side=='above'else r<float(value)

@pytest.mark.parametrize('value,side',[(.0001,'below'),(.00001,'below'),(float('nan'),'above'),(float('inf'),'below'),(0.,'above'),(-1.,'below')])
def test_no_positive_quote_is_unknown_not_zero_or_fabricated(value,side):
    assert math.isnan(USQuoteReference('2024-01-10').boundary(value,side))

@pytest.mark.parametrize('day',['2011-02-10','2026-10-01','2024-02-30',None,'2024-01-10T00:00:00Z'])
def test_outside_reference_schedule_or_nondate_rejects(day):
    with pytest.raises(ValueError):USQuoteReference(day)

@pytest.mark.parametrize('value',[True,[],{},'0.1'])
def test_quote_boundary_requires_numeric_not_implicit_strings(value):
    with pytest.raises(ValueError):USQuoteReference('2024-01-10').boundary(value,'above')

def test_legacy_profile_and_all_nonchannel_source_fields_are_preserved():
    o,p,b=inputs();old=system2_inputs(o,p,b);new=system2_inputs(o,p,b,quote_profile='us_common_min_quote_reference')
    for key in old:
        if key not in ('entry','exit'):pd.testing.assert_frame_equal(old[key],new[key],check_exact=True)
    assert old['entry'].iloc[55,0]==pytest.approx(o['high'].iloc[1:56,0].max()+.01)
    assert (new['entry'].where(new['known'])>o['high']).where(new['known'],True).all().all()

def test_low_price_channels_no_longer_subtract_a_cent_and_no_future_leak():
    o,p,b=inputs()
    for f in [p,*o.values()]:f/=1000.
    a=system2_inputs(o,p,b,quote_profile='us_common_min_quote_reference');cut=65
    prefix=system2_inputs({k:f.iloc[:cut]for k,f in o.items()},p.iloc[:cut],b.iloc[:cut],quote_profile='us_common_min_quote_reference')
    for k in a:pd.testing.assert_frame_equal(a[k].iloc[:cut],prefix[k],check_exact=True)
    assert a['exit'].where(a['known']).min().min()>0
