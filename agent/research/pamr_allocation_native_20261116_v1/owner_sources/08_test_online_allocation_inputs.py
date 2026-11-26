"""Actual funded reference and completed-window admission boundaries."""
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.online_allocation_inputs import moving_average_window,funded_reference_weights


def test_funded_reference_zero_entrants_and_initialization():
    a=funded_reference_weights(['A','B','C'],{'A':{'size':2},'B':{'size':1}},dict(A=10.,B=30.))
    np.testing.assert_array_equal(a,[.4,.6,0.])
    b=funded_reference_weights(['B','C'],{'A':{'size':2}},dict(A=10.))
    np.testing.assert_array_equal(b,[.5,.5])
    with pytest.raises(ValueError):funded_reference_weights(['A'],{'A':{'size':2}},dict(A=None))


def test_completed_window_prefix_and_unknown_boundary():
    dates=pd.bdate_range('2024-01-02',periods=12)
    p=pd.DataFrame({'A':np.arange(12)+100.,'B':np.arange(12)+50.},index=dates);e=p*0==1
    w=moving_average_window(p,e,['B','A'],as_of=dates[7])
    pd.testing.assert_frame_equal(w,p.loc[dates[3]:dates[7],['A','B']],check_exact=True)
    changed=p.copy();changed.loc[changed.index>dates[7]]*=17
    pd.testing.assert_frame_equal(w,moving_average_window(changed,e,['A','B'],as_of=dates[7]),check_exact=True)
    pd.testing.assert_frame_equal(w,moving_average_window(p.loc[:dates[7]],e.loc[:dates[7]],['A','B'],as_of=dates[7]),check_exact=True)
    e.loc[dates[5],'A']=True
    with pytest.raises(ValueError,match='Unknown'):moving_average_window(p,e,['A','B'],as_of=dates[7])
    with pytest.raises(ValueError,match='Mature'):moving_average_window(p,e,['A','B'],as_of=dates[3])
