import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.monthly_share_volume import monthly_share_volume_inputs
from src.factors.registry import Registry

def daily_panel():
    idx=xcals.get_calendar('XNYS',start='2019-01-01',end='2023-01-01').sessions_in_range('2019-01-02','2022-12-30');steps=np.arange(len(idx));columns=[f'S{i}' for i in range(12)]
    close=pd.DataFrame({s:100*np.exp(steps*(i+1)*.00003) for i,s in enumerate(columns)},index=idx);volume=pd.DataFrame({s:np.full(len(idx),(i+1)*100.) for i,s in enumerate(columns)},index=idx)
    dates=pd.DatetimeIndex([idx[idx.to_period('M')==m][-1] for m in pd.period_range('2021-01','2022-12',freq='M')]);eligible=pd.DataFrame(True,index=dates,columns=columns)
    return close,volume,dates,eligible

def test_monthly_endpoints_match_independent_five_return_product_and_volume():
    close,volume,dates,eligible=daily_panel();r=monthly_share_volume_inputs(close,volume,dates,eligible);p=r['panel'];day=dates[-1];month=day.to_period('M');ends=close.groupby(close.index.to_period('M')).last()
    expected=np.prod([ends.loc[month-lag,'S5']/ends.loc[month-lag-1,'S5'] for lag in range(1,6)])-1
    observed=p['lagged_month_close'].at[day,'S5']/p['lagged_six_month_close'].at[day,'S5']-1;assert observed==pytest.approx(expected)
    monthly=volume.groupby(volume.index.to_period('M')).sum();assert p['mean_monthly_share_volume'].at[day,'S5']==pytest.approx(monthly.loc[month-5:month,'S5'].mean())
    assert p['complete_observed_months'].at[day,'S5']==48
    reg=Registry();control=reg.compute('core_lagged_monthly_momentum_decile',p);source=reg.compute('core_high_share_volume_momentum',p)
    for date in dates:
        mom=p['lagged_month_close'].loc[date]/p['lagged_six_month_close'].loc[date]-1;bins=pd.qcut(mom,10,labels=False,duplicates='drop')+1;volbins=pd.qcut(p['mean_monthly_share_volume'].loc[date],3,labels=False,duplicates='drop')+1
        pd.testing.assert_series_equal(control.loc[date],bins.astype(float).rename(date))
        pd.testing.assert_series_equal(source.loc[date],bins.where(volbins.eq(3)).astype(float).rename(date))

def test_interior_missing_month_invalidates_momentum_without_calendar_compression():
    close,volume,dates,eligible=daily_panel();month=dates[-1].to_period('M')-3;day=close.index[close.index.to_period('M')==month][5];close.loc[day,'S5']=np.nan
    r=monthly_share_volume_inputs(close,volume,dates,eligible)['panel'];assert np.isnan(r['lagged_month_close'].at[dates[-1],'S5'])

def test_volume_minimum_five_of_six_months_and_no_partial_sum():
    close,volume,dates,eligible=daily_panel();last=dates[-1].to_period('M')
    for month in [last-1,last-3]:
        volume.loc[volume.index[volume.index.to_period('M')==month][0],'S5']=np.nan
    result=monthly_share_volume_inputs(close,volume,dates,eligible);assert np.isnan(result['panel']['mean_monthly_share_volume'].at[dates[-1],'S5'])
    assert np.isnan(result['monthly_share_volume'].at[last-1,'S5'])

def test_future_mutations_and_truncated_history_do_not_change_earlier_inputs():
    close,volume,dates,eligible=daily_panel();pivot=dates[11];first=monthly_share_volume_inputs(close,volume,dates,eligible)['panel'];changed=close.copy();shares=volume.copy();changed.loc[changed.index>pivot]*=100;shares.loc[shares.index>pivot]*=100
    other=monthly_share_volume_inputs(changed,shares,dates,eligible)['panel'];short=monthly_share_volume_inputs(close.loc[:pivot],volume.loc[:pivot],dates[:12],eligible.iloc[:12])['panel']
    for key in first:
        pd.testing.assert_frame_equal(first[key].loc[:pivot],other[key].loc[:pivot],check_exact=True);pd.testing.assert_frame_equal(first[key].loc[:pivot],short[key],check_exact=True)

def test_universe_and_unknown_boolean_contract():
    close,volume,dates,eligible=daily_panel();p=monthly_share_volume_inputs(close,volume,dates,eligible)['panel'];p['selection_eligible'].loc[:,'S5']=False
    reg=Registry();assert reg.compute('core_lagged_monthly_momentum_decile',p)['S5'].isna().all()
    p['selection_eligible']=p['selection_eligible'].astype('boolean');p['selection_eligible'].iloc[0,0]=pd.NA
    from src.factors.registry import RegistryError
    with pytest.raises(RegistryError):reg.compute('core_high_share_volume_momentum',p)

def test_source_warmup_applies_after_bins_and_ties_not_broken():
    close,volume,dates,eligible=daily_panel();p=monthly_share_volume_inputs(close,volume,dates,eligible)['panel'];p['complete_observed_months'].loc[:,'S5']=23
    out=Registry().compute('core_lagged_monthly_momentum_decile',p);assert out['S5'].isna().all()
    p['complete_observed_months'].loc[:,'S5']=24;out=Registry().compute('core_lagged_monthly_momentum_decile',p);assert out['S5'].notna().all()

@pytest.mark.parametrize('broken',['session','decision'])
def test_noncalendar_inputs_reject(broken):
    close,volume,dates,eligible=daily_panel()
    if broken=='session':close=close.drop(close.index[100]);volume=volume.reindex(close.index)
    else:dates=pd.DatetimeIndex([dates[-1]-pd.Timedelta(days=1)]);eligible=eligible.reindex(dates)
    with pytest.raises(ValueError):monthly_share_volume_inputs(close,volume,dates,eligible)

def test_fractional_volume_sum_is_independent_of_memory_layout_and_future_edits():
    close,volume,dates,eligible=daily_panel();values=volume.to_numpy()+np.arange(len(volume))[:,None]/53
    left=pd.DataFrame(np.array(values,order='F'),index=volume.index,columns=volume.columns)
    right=pd.DataFrame(np.array(values,order='C'),index=volume.index,columns=volume.columns)
    pivot=dates[11];right.loc[right.index>pivot]*=11
    first=monthly_share_volume_inputs(close,left,dates,eligible)['panel'];other=monthly_share_volume_inputs(close,right,dates,eligible)['panel']
    pd.testing.assert_frame_equal(first['mean_monthly_share_volume'].loc[:pivot],other['mean_monthly_share_volume'].loc[:pivot],check_exact=True)
