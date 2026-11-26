import numpy as np
import pandas as pd
import pytest
from labels import labels_at_horizon,phase_dates


def sample():
    dates=pd.date_range('2020-12-31',periods=12,freq='ME')
    labels=pd.DataFrame({'A':.1,'B':.2},index=dates)
    ends=pd.Series(dates+pd.offsets.MonthEnd(1),index=dates)
    return labels,ends


def test_original_label_exact_and_long_horizon_excludes_immature_tail():
    y,e=sample();one,oe=labels_at_horizon(y,e,1)
    pd.testing.assert_frame_equal(one,y,check_exact=True);pd.testing.assert_series_equal(oe,e,check_exact=True)
    three,te=labels_at_horizon(y,e,3)
    assert len(three)==10 and te.iloc[0]==e.iloc[2]
    assert three.iloc[0]['A']==pytest.approx(1.1**3-1)
    assert three.iloc[-1]['B']==pytest.approx(1.2**3-1)


def test_missing_terminal_month_does_not_become_zero_or_disappear_from_window():
    y,e=sample();y.iloc[4,0]=np.nan
    three,_=labels_at_horizon(y,e,3)
    assert three['A'].iloc[2:5].isna().all() and three['A'].iloc[[0,1,5]].notna().all()
    assert three['B'].notna().all()


def test_all_frozen_phases_are_nonoverlapping_and_partition_decisions():
    y,e=sample();six,se=labels_at_horizon(y,e,6)
    phases=[phase_dates(six.index,se,6,p) for p in range(6)]
    assert sorted(d for phase in phases for d in phase)==list(six.index)
    assert se.loc[phases[0][0]]==phases[0][1]


def test_future_unmatured_label_cannot_change_an_already_matured_long_label():
    y,e=sample();three,te=labels_at_horizon(y,e,3);pivot=e.iloc[5]
    y.loc[e>pivot]*=-3;other,oe=labels_at_horizon(y,e,3)
    pd.testing.assert_frame_equal(three.loc[te<=pivot],other.loc[oe<=pivot],check_exact=True)


def test_nonconsecutive_months_and_bad_maturity_are_rejected():
    y,e=sample()
    with pytest.raises(ValueError,match='Consecutive'):labels_at_horizon(y.drop(y.index[2]),e.drop(e.index[2]),3)
    e.iloc[3]=y.index[3]
    with pytest.raises(ValueError,match='mature'):labels_at_horizon(y,e,3)
