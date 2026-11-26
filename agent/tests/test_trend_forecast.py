"""Source-input clocks, unit invariance and statistical learner causality."""
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.trend_ma_inputs import trend_monthly_inputs,TREND_HORIZONS
from src.quantlib.trend_forecast import trend_cross_section,lagged_trend_coefficients
from src.factors.registry import Registry

def daily(end='2022-12-30'):
 idx=xcals.get_calendar('XNYS',start='2019-12-01',end='2024-01-01').sessions_in_range('2020-01-02',end)
 return pd.DataFrame({'A':20*np.exp(np.arange(len(idx))*.001),'B':30*np.exp(np.sin(np.arange(len(idx))/13)*.1)},index=idx)

def test_pure_split_unit_index_does_not_create_a_trend_or_return():
 f=daily();day=pd.Timestamp('2021-06-01');original=trend_monthly_inputs(f,[],[]);split=f.copy();split.loc[day:,'A']/=4
 other=trend_monthly_inputs(split,[dict(symbol='A',date='2021-06-01',ratio=4.,source='fixture')],[])
 for L in TREND_HORIZONS:pd.testing.assert_frame_equal(original['features'][L],other['features'][L],check_exact=True)
 pd.testing.assert_frame_equal(original['labels'],other['labels'],check_exact=True)


def test_partial_prefixes_are_explicit_but_internal_holes_are_not_compressed():
 f=daily();result=trend_monthly_inputs(f,[],[])
 assert result['observed_lengths'][1000].iloc[0,0]==len(f.loc[:'2020-01-31'])
 assert result['features'][1000].iloc[0,0]==pytest.approx(f.loc[:'2020-01-31','A'].mean()/f.at[pd.Timestamp('2020-01-31'),'A'])
 hole=f.copy();hole.loc['2021-04-14','A']=np.nan;other=trend_monthly_inputs(hole,[],[])
 assert pd.isna(other['features'][1000].at[pd.Timestamp('2021-04-30'),'A'])
 assert pd.notna(other['features'][3].at[pd.Timestamp('2021-04-30'),'A'])
 assert pd.isna(other['labels'].at[pd.Timestamp('2021-03-31'),'A'])
 assert pd.notna(other['labels'].at[pd.Timestamp('2021-04-30'),'A'])
 assert f.index.equals(hole.index)


def test_unknown_event_blocks_only_crossed_windows_and_labels():
 f=daily();r=trend_monthly_inputs(f,[],[dict(symbol='A',date='2021-04-14',source='unknown-stock-right')])
 assert pd.isna(r['features'][1000].at[pd.Timestamp('2021-04-30'),'A'])
 assert pd.notna(r['features'][3].at[pd.Timestamp('2021-04-30'),'A'])
 assert pd.isna(r['labels'].at[pd.Timestamp('2021-03-31'),'A']) and pd.notna(r['labels'].at[pd.Timestamp('2021-04-30'),'A'])
 assert pd.notna(r['features'][1000].at[pd.Timestamp('2021-03-31'),'A'])


def test_future_event_and_price_mutations_leave_all_earlier_features_exact():
 f=daily();cut=pd.Timestamp('2021-12-31');a=trend_monthly_inputs(f,[],[]);changed=f.copy();changed.loc[changed.index>cut]*=7
 b=trend_monthly_inputs(changed,[dict(symbol='A',date='2022-08-01',ratio=3.,source='future')],[dict(symbol='B',date='2022-10-01',source='future')])
 c=trend_monthly_inputs(f.loc[:cut],[],[])
 for L in TREND_HORIZONS:
  pd.testing.assert_frame_equal(a['features'][L].loc[:cut],b['features'][L].loc[:cut],check_exact=True)
  pd.testing.assert_frame_equal(a['features'][L].loc[:cut],c['features'][L],check_exact=True)


def test_missing_session_or_duplicate_split_fails_and_live_month_is_not_completed():
 f=daily()
 with pytest.raises(ValueError,match='Complete XNYS'):trend_monthly_inputs(f.drop(f.index[3]),[],[])
 e=dict(symbol='A',date='2021-06-01',ratio=4.,source='fixture')
 with pytest.raises(ValueError,match='Unique sourced'):trend_monthly_inputs(f,[e,e],[])
 r=trend_monthly_inputs(f.loc[:'2022-11-15'],[],[])
 assert r['labels'].index[-1]==pd.Timestamp('2022-10-31') and pd.isna(r['label_ends'].iloc[-1])


def test_cross_section_recovers_known_slopes_with_intercept_and_no_regularization():
 rng=np.random.default_rng(51);x=rng.normal(size=(100,4));beta=np.array([.2,-.4,.7,.1]);y=.3+x@beta
 got,rec=trend_cross_section(x,y)
 np.testing.assert_allclose(got,beta,rtol=1e-12,atol=1e-12);assert rec['intercept']==pytest.approx(.3)


def test_duplicate_and_constant_regressors_are_omitted_not_unknown_slopes():
 rng=np.random.default_rng(8);a=rng.normal(size=100);b=rng.normal(size=100);x=np.column_stack([a,a,b,np.ones(100)])
 beta,rec=trend_cross_section(x,.1+2*a-b)
 assert len(rec['omitted_columns'])==2 and all(beta[i]==0 for i in rec['omitted_columns'])
 np.testing.assert_allclose(x@beta+rec['intercept'],.1+2*a-b,atol=1e-12)
 assert trend_cross_section(np.ones((20,4)),np.arange(20))[0] is None
 assert trend_cross_section(np.full((20,4),np.nan),np.arange(20))[0] is None


def synthetic():
 rng=np.random.default_rng(3);dates=pd.date_range('2020-01-31',periods=32,freq='ME');cols=list('ABCDEF')
 features={L:pd.DataFrame(rng.uniform(.2,2.,(32,6)),index=dates,columns=cols) for L in [3,5]}
 labels=features[3]*.1-features[5]*.2+.3
 ends=pd.Series(list(dates[1:])+[pd.NaT],index=dates,dtype='datetime64[ns]');eligible=labels.notna()
 return features,labels,ends,eligible


def test_smoothing_uses_past12_calendar_rows_and_only_mature_labels():
 f,y,end,eligible=synthetic();r=lagged_trend_coefficients(f,y,end,eligible);day=y.index[20]
 np.testing.assert_allclose(r['averaged_coefficients'].loc[day],[.1,-.2],atol=1e-12)
 c=r['clocks'][20];assert len(c['coefficient_months'])==12 and c['latest_mature_label_end']==str(day.date())
 assert c['coefficient_months'][-1]==str(y.index[19].date())


def test_future_labels_and_current_future_eligibility_do_not_mask_prediction_coefficients():
 f,y,end,eligible=synthetic();cut=y.index[20];a=lagged_trend_coefficients(f,y,end,eligible)
 yy=y.copy();yy.loc[cut:]*=-100;ee=eligible.copy();ee.loc[cut:]=False;ff={k:v.copy() for k,v in f.items()}
 for value in ff.values():value.loc[value.index>cut]*=99
 b=lagged_trend_coefficients(ff,yy,end,ee)
 pd.testing.assert_frame_equal(a['averaged_coefficients'].loc[:cut],b['averaged_coefficients'].loc[:cut],check_exact=True)
 # A last current month with no future label still receives a valid forecast.
 assert a['averaged_coefficients'].iloc[-1].notna().all()


def test_failed_coeff_month_does_not_extend_window_to_find_an_older_success():
 f,y,end,eligible=synthetic();y.iloc[10]=np.nan;r=lagged_trend_coefficients(f,y,end,eligible);c=r['clocks'][21]
 assert len(c['coefficient_months'])==12 and c['fitted_months']==11
 assert c['coefficient_months'][0]==str(y.index[9].date())


def test_wrong_calendar_endpoint_or_feature_axes_rejected():
 f,y,end,eligible=synthetic();bad=end.copy();bad.iloc[3]=y.index[3]
 with pytest.raises(ValueError,match='Next-calendar'):lagged_trend_coefficients(f,y,bad,eligible)
 ff={k:v.drop(v.index[3]) for k,v in f.items()}
 with pytest.raises(ValueError,match='Exactly aligned'):lagged_trend_coefficients(ff,y,end,eligible)


def test_Registry_current_forecast_does_not_require_current_future_return():
 f=daily();m=trend_monthly_inputs(f,[],[]);q=lagged_trend_coefficients(m['features'],m['labels'],m['label_ends'],m['eligible']);inputs=dict(close=m['nominal_month_close'])
 for L in TREND_HORIZONS:
  inputs[f'trend_ma_{L}']=m['features'][L]
  inputs[f'trend_beta_{L}']=pd.DataFrame(np.repeat(q['averaged_coefficients'][L].to_numpy()[:,None],2,axis=1),index=inputs['close'].index,columns=inputs['close'].columns)
 result=Registry().compute('core_equity_trend_forecast',inputs)
 assert m['labels'].iloc[-1].isna().all() and result.iloc[-1].notna().all()
