"""AR2 formula, right-end availability and strict monthly pair admission."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from backtest.loaders.ar2_spread import monthly_ar2_spread


@pytest.fixture
def inputs():
    calendar = xcals.get_calendar('XNYS', start='2023-01-01', end='2023-04-30')
    index = calendar.sessions_in_range('2023-01-03', '2023-03-31')
    prices = {name:pd.DataFrame({'A':value,'B':value*2},index=index)
              for name,value in [('high',102.),('low',98.),('close',101.)]}
    volume = pd.DataFrame(100.,index=index,columns=['A','B'])
    mask = pd.DataFrame(False,index=index,columns=volume.columns)
    decisions = pd.DatetimeIndex(['2023-01-31','2023-02-28','2023-03-31'])
    return prices, volume, mask, decisions


def run(prices,volume,mask,decisions):
    return monthly_ar2_spread(prices,volume,decisions,event_mask=mask)


@pytest.mark.parametrize('current_eta,expected_q',[(.05,.02),(.15,-.02)])
def test_exact_two_session_log_formula_and_negative_known_zero(current_eta,expected_q):
    index = pd.DatetimeIndex(['2023-01-30','2023-01-31'])
    prices = {name:pd.DataFrame({'A':np.exp(value)},index=index) for name,value in
        [('high',np.array([.2,current_eta+.2])),('low',np.array([-.2,current_eta-.2])),
         ('close',np.array([.1,current_eta]))]}
    volume = pd.DataFrame(100.,index=index,columns=['A'])
    mask = pd.DataFrame(False,index=index,columns=['A'])
    result = run(prices,volume,mask,index[-1:])
    assert np.isnan(result['daily_squared_spread'].iloc[0,0])
    assert result['daily_squared_spread'].iloc[1,0] == pytest.approx(expected_q,abs=1e-15)
    assert result['daily_spread'].iloc[1,0] == pytest.approx(np.sqrt(max(expected_q,0)),abs=1e-14)
    assert result['spread'].isna().all().all()  # Two rows are not a complete month.


def test_constant_log_midpoint_offset_and_global_scale_invariance(inputs):
    prices,volume,mask,decisions = inputs
    result = run(prices,volume,mask,decisions)
    expected = 2*abs(np.log(101.)-(np.log(102.)+np.log(98.))/2)
    np.testing.assert_allclose(result['spread'],expected,atol=1e-14,rtol=0)
    scaled = run({k:f*1234 for k,f in prices.items()},volume,mask,decisions)
    for key in ['spread','daily_squared_spread','daily_spread']:
        np.testing.assert_allclose(scaled[key],result[key],atol=1e-14,rtol=0,equal_nan=True)


def test_negative_pair_statistics_are_valid_monthly_zero_not_missing(inputs):
    prices,volume,mask,decisions = inputs
    eta = np.arange(len(volume))*.1
    for field,offset in [('high',.2),('low',-.2),('close',.05)]:
        prices[field].loc[:,'A'] = np.exp(eta+offset)
    result = run(prices,volume,mask,decisions)
    assert result['daily_squared_spread'].A.iloc[1:].lt(0).all()
    assert result['spread'].A.eq(0).all()
    assert result['daily_spread'].A.iloc[1:].eq(0).all()


def test_daily_truncate_and_square_root_must_precede_monthly_mean(inputs):
    prices,volume,mask,decisions = inputs
    eta = (np.arange(len(volume))%2)*.2
    for field,offset in [('high',.3),('low',-.3),('close',.05)]:
        prices[field].loc[:,'A'] = np.exp(eta+offset)
    result = run(prices,volume,mask,decisions)
    q = result['daily_squared_spread'].loc['2023-01','A']
    assert q.lt(0).any() and q.gt(0).any()
    expected = np.sqrt(q.clip(lower=0)).mean()
    assert result['spread'].at[decisions[0],'A'] == pytest.approx(expected)
    assert abs(expected-np.sqrt(max(q.mean(),0)))>1e-4
    assert abs(expected-np.sqrt(q.clip(lower=0).mean()))>1e-4


def test_right_end_month_uses_previous_close_and_current_midpoint_only(inputs):
    prices,volume,mask,decisions = inputs
    before = run(prices,volume,mask,decisions)
    altered = {k:f.copy() for k,f in prices.items()}
    for field in altered: altered[field].loc['2023-02-01','A'] *= 1.05
    after = run(altered,volume,mask,decisions)
    pd.testing.assert_series_equal(before['spread'].loc[decisions[0]],after['spread'].loc[decisions[0]],check_exact=True)
    assert after['daily_squared_spread'].at[pd.Timestamp('2023-02-01'),'A'] != before['daily_squared_spread'].at[pd.Timestamp('2023-02-01'),'A']
    same_midpoint = {k:f.copy() for k,f in prices.items()}
    same_midpoint['close'].loc['2023-02-01','A'] = 99.
    c = run(same_midpoint,volume,mask,decisions)['daily_squared_spread']
    assert c.at[pd.Timestamp('2023-02-01'),'A'] == before['daily_squared_spread'].at[pd.Timestamp('2023-02-01'),'A']
    assert c.at[pd.Timestamp('2023-02-02'),'A'] != before['daily_squared_spread'].at[pd.Timestamp('2023-02-02'),'A']


def test_future_changes_and_true_prefix_preserve_prior_months_exactly(inputs):
    prices,volume,mask,decisions = inputs
    original = run(prices,volume,mask,decisions)
    altered = {k:f.copy() for k,f in prices.items()};v2=volume.copy();m2=mask.copy()
    for f in altered.values(): f.loc['2023-03-01':] *= 7
    v2.loc['2023-03-01':] = 0.;m2.loc['2023-03-01':] = True
    future = run(altered,v2,m2,decisions[:2])
    prefix = run({k:f.loc[:decisions[1]] for k,f in prices.items()},
                 volume.loc[:decisions[1]],mask.loc[:decisions[1]],decisions[:2])
    for result in [future,prefix]:
        pd.testing.assert_frame_equal(original['spread'].iloc[:2],result['spread'],check_exact=True)
        for key in ['daily_squared_spread','daily_spread']:
            pd.testing.assert_frame_equal(original[key].loc[:decisions[1]],result[key].loc[:decisions[1]],check_exact=True)


def test_twelve_complete_pairs_are_required_not_twelve_applicable_days(inputs):
    prices,volume,mask,decisions = inputs
    volume.loc[:,'A']=0.
    february = volume.index[volume.index.month==2]
    volume.loc[february[:13],'A']=100.
    accepted = run(prices,volume,mask,decisions)
    assert accepted['daily_squared_spread'].loc[february,'A'].notna().sum()==12
    assert np.isfinite(accepted['spread'].at[decisions[1],'A'])
    volume.loc[february[12],'A']=0.
    rejected = run(prices,volume,mask,decisions)
    assert rejected['daily_squared_spread'].loc[february,'A'].notna().sum()==11
    assert np.isnan(rejected['spread'].at[decisions[1],'A'])
    assert rejected['spread'].B.notna().all()


@pytest.mark.parametrize('bad',['zero_volume','volume_nan','low_zero','high_inf',
    'equal_range','reversed_range','close_outside','close_nan'])
def test_bad_bar_masks_both_pairs_without_carry_or_cross_asset_contagion(inputs,bad):
    prices,volume,mask,decisions = inputs;day=volume.index[8];next_day=volume.index[9]
    if bad=='zero_volume': volume.loc[day,'A']=0.
    elif bad=='volume_nan': volume.loc[day,'A']=np.nan
    elif bad=='low_zero': prices['low'].loc[day,'A']=0.
    elif bad=='high_inf': prices['high'].loc[day,'A']=np.inf
    elif bad=='equal_range': prices['high'].loc[day,'A']=98.
    elif bad=='reversed_range': prices['high'].loc[day,'A']=97.
    elif bad=='close_outside': prices['close'].loc[day,'A']=110.
    else: prices['close'].loc[day,'A']=np.nan
    q=run(prices,volume,mask,decisions)['daily_squared_spread']
    assert q.loc[[day,next_day],'A'].isna().all()
    assert np.isfinite(q.loc[volume.index[10],'A']) and q.B.iloc[1:].notna().all()


def test_event_month_and_preceding_actual_session_invalidate_whole_month(inputs):
    prices,volume,mask,decisions = inputs
    mask.loc['2023-01-31','A']=True
    result=run(prices,volume,mask,decisions)
    assert result['spread'].A.iloc[:2].isna().all() and np.isfinite(result['spread'].A.iloc[2])
    assert result['spread'].B.notna().all()
    assert np.isfinite(result['daily_squared_spread'].at[pd.Timestamp('2023-01-31'),'A'])


def test_complete_month_calendar_and_last_actual_session_required(inputs):
    prices,volume,mask,decisions=inputs;drop=volume.index[3]
    with pytest.raises(ValueError,match='Complete XNYS'):
        run({k:f.drop(drop) for k,f in prices.items()},volume.drop(drop),mask.drop(drop),decisions)
    with pytest.raises(ValueError,match='Completed XNYS'):
        run(prices,volume,mask,pd.DatetimeIndex(['2023-03-30']))
    partial=run({k:f.iloc[2:] for k,f in prices.items()},volume.iloc[2:],mask.iloc[2:],decisions)
    assert partial['spread'].iloc[0].isna().all() and partial['spread'].iloc[1:].notna().all().all()


@pytest.mark.parametrize('problem',['price_axes','volume_axes','event_axes','unknown_events',
    'integer_events','duplicate_columns','duplicate_decision','aware_decision','non_session'])
def test_exact_axes_known_flags_and_decision_contract(inputs,problem):
    prices,volume,mask,decisions=inputs
    if problem=='price_axes': prices['high']=prices['high'].iloc[::-1]
    elif problem=='volume_axes': volume=volume[volume.columns[::-1]]
    elif problem=='event_axes': mask=mask.iloc[1:]
    elif problem=='unknown_events': mask=mask.astype('boolean');mask.iloc[0,0]=pd.NA
    elif problem=='integer_events': mask=mask.astype(int)
    elif problem=='duplicate_columns':
        for f in [*prices.values(),volume,mask]: f.columns=['A','A']
    elif problem=='duplicate_decision': decisions=pd.DatetimeIndex([decisions[0],decisions[0]])
    elif problem=='aware_decision': decisions=decisions.tz_localize('UTC')
    else: decisions=pd.DatetimeIndex(['2023-01-07'])
    with pytest.raises(ValueError): run(prices,volume,mask,decisions)


def test_wide_positive_range_has_no_unfrozen_corwin_schultz_ratio_cap(inputs):
    prices,volume,mask,decisions=inputs
    prices['high'].loc[:,'A']=1000.;prices['low'].loc[:,'A']=1.;prices['close'].loc[:,'A']=100.
    assert run(prices,volume,mask,decisions)['spread'].A.notna().all()


def test_close_range_tolerance_is_relative_to_the_high(inputs):
    prices,volume,mask,decisions=inputs;day=volume.index[8]
    prices['close'].loc[day,'A']=102.+102.*.5e-10
    assert np.isfinite(run(prices,volume,mask,decisions)['daily_squared_spread'].at[day,'A'])
    prices['close'].loc[day,'A']=102.+102.*2e-10
    assert run(prices,volume,mask,decisions)['daily_squared_spread'].loc[volume.index[8:10],'A'].isna().all()


def test_actual_holiday_month_end_is_not_a_calendar_monthend_or_businessday_proxy():
    calendar=xcals.get_calendar('XNYS',start='2024-01-01',end='2024-04-10')
    index=calendar.sessions_in_range('2024-01-02','2024-03-28')
    prices={name:pd.DataFrame({'A':value},index=index)
            for name,value in [('high',102.),('low',98.),('close',101.)]}
    volume=pd.DataFrame(100.,index=index,columns=['A']);mask=volume.eq(-1)
    result=run(prices,volume,mask,pd.DatetimeIndex(['2024-03-28']))
    assert np.isfinite(result['spread'].iloc[0,0])
    with pytest.raises(ValueError,match='observed'):
        run(prices,volume,mask,pd.DatetimeIndex(['2024-03-29']))
