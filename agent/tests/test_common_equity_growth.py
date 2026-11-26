"""Exact calendar lags,source ratio and positive-equity boundaries."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from src.factors.registry import Registry
from backtest.loaders.sec_common_equity import common_equity_one_year_inputs


def fixture():
    cal=xcals.get_calendar('XNYS',start='2021-12-20',end='2025-01-10')
    months=pd.period_range('2022-01','2024-12',freq='M')
    dates=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in months])
    values=pd.DataFrame({'A':np.arange(36.)+100.,'B':np.arange(36.)+200.},index=dates)
    return values,dates[12:]


def test_exact_twelve_calendar_months_and_unknown_not_compressed():
    values,dates=fixture();values.iloc[4,0]=np.nan
    fields=common_equity_one_year_inputs(values,dates)
    assert fields['fund:conditional_common_equity_lag12m'].iloc[0,0]==100.
    assert pd.isna(fields['fund:conditional_common_equity_lag12m'].iloc[4,0])
    assert fields['fund:conditional_common_equity_lag12m'].iloc[5,0]==105.
    raw=Registry().compute('core_neg_common_equity_growth_1y',fields)
    assert raw.iloc[0,0]==pytest.approx(-112/100)and pd.isna(raw.iloc[4,0])


@pytest.mark.parametrize('problem',['missing_month','wrong_monthend','duplicate_column'])
def test_malformed_snapshot_axes_rejected(problem):
    values,dates=fixture()
    if problem=='missing_month':values=values.drop(values.index[3])
    elif problem=='wrong_monthend':values.index=pd.DatetimeIndex([d-pd.Timedelta(days=1)if i==3 else d for i,d in enumerate(values.index)])
    else:values.columns=['A','A']
    with pytest.raises(ValueError):common_equity_one_year_inputs(values,dates)


@pytest.mark.parametrize('bad',[0.,-1.,np.nan,np.inf])
def test_zero_negative_or_missing_equity_not_growth(bad):
    values,dates=fixture();fields=common_equity_one_year_inputs(values,dates)
    fields['fund:conditional_common_equity'].iloc[2,0]=bad
    fields['fund:conditional_common_equity_lag12m'].iloc[3,0]=bad
    raw=Registry().compute('core_neg_common_equity_growth_1y',fields)
    assert pd.isna(raw.iloc[2,0])and pd.isna(raw.iloc[3,0])


def test_actual_lag_and_registry_prefix_do_not_read_future_values():
    values,dates=fixture();end=dates[10]
    a=common_equity_one_year_inputs(values,dates[:11]);values.loc[values.index>end]*=100
    b=common_equity_one_year_inputs(values,dates[:11])
    for key in a:pd.testing.assert_frame_equal(a[key],b[key],check_exact=True)
