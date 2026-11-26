import numpy as np
import pandas as pd
import pytest
from src.quantlib.factor_momentum import diagnostic_group_spread,matured_factor_momentum_weights


def inputs():
    dates=pd.date_range('2020-01-31',periods=36,freq='ME')
    spread=pd.DataFrame(dict(A=.02,B=-.01,C=0.),index=dates)
    maturity=pd.Series(dates.tz_localize('UTC')+pd.Timedelta(hours=21),index=dates)
    labels=pd.to_datetime(['2021-01-29','2021-02-26'])
    decisions=pd.Series(labels.tz_localize('UTC')+pd.Timedelta(hours=20),index=labels)
    return spread,maturity.copy(),maturity,decisions


def test_sign_average_and_zero_l1_contract():
    values,endpoints,maturity,decisions=inputs();weights,proof=matured_factor_momentum_weights(values,endpoints,maturity,decisions)
    assert weights.iloc[0].tolist()==[.5,-.5,0.]
    assert proof[0]['required_end_months']==[str(x)for x in pd.period_range('2020-01','2020-12',freq='M')]


def test_current_and_future_diagnostic_returns_do_not_enter():
    values,endpoints,maturity,decisions=inputs();expected,_=matured_factor_momentum_weights(values,endpoints,maturity,decisions.iloc[:1])
    changed=values.copy();changed.loc['2021-01-01':]*=-1000
    actual,_=matured_factor_momentum_weights(changed,endpoints,maturity,decisions.iloc[:1])
    pd.testing.assert_frame_equal(expected,actual,check_exact=True)
    prior=values.index.to_period('M')<pd.Period('2021-01')
    truncated,_=matured_factor_momentum_weights(values[prior],endpoints[prior],maturity[prior],decisions.iloc[:1])
    pd.testing.assert_frame_equal(expected,truncated,check_exact=True)


def test_calendar_gap_not_positional_shift_and_no_factorwise_rescue():
    values,endpoints,maturity,decisions=inputs();values.loc['2020-03-31','A']=np.nan
    actual,_=matured_factor_momentum_weights(values,endpoints,maturity,decisions.iloc[:1]);assert actual.isna().all().all()
    values,endpoints,maturity,decisions=inputs();values=values.drop(pd.Timestamp('2020-03-31'));maturity=maturity.reindex(values.index);endpoints=endpoints.reindex(values.index)
    actual,_=matured_factor_momentum_weights(values,endpoints,maturity,decisions.iloc[:1]);assert actual.isna().all().all()


def test_unmatured_selected_row_not_replaced_by_older():
    values,endpoints,maturity,decisions=inputs();maturity.loc['2020-12-31']=pd.Timestamp('2021-01-29T20:01Z')
    # Later source endpoints remain ordered after this explicitly delayed row.
    actual,_=matured_factor_momentum_weights(values,endpoints,maturity,decisions.iloc[:1]);assert actual.isna().all().all()


def test_diagnostic_spread_uses_one_period_not_cumulative_difference():
    returns=pd.DataFrame([[.01,.02,.03,.04,.05],[.02,.03,.04,.05,.06]],columns=[f'Group_{i}'for i in range(1,6)])
    equity=(1+returns).cumprod()
    assert diagnostic_group_spread(equity).to_numpy()==pytest.approx([.04,.04])


@pytest.mark.parametrize('bad',['columns','nonpositive','unordered'])
def test_malformed_group_indices(bad):
    frame=pd.DataFrame(np.ones((2,5)),columns=[f'Group_{i}'for i in range(1,6)])
    if bad=='columns':frame.columns=list('ABCDE')
    if bad=='nonpositive':frame.iloc[0,0]=0
    if bad=='unordered':frame=frame.iloc[::-1]
    with pytest.raises(ValueError):diagnostic_group_spread(frame)


def test_all_zero_history_unknown():
    values,endpoints,maturity,decisions=inputs();values*=0
    actual,_=matured_factor_momentum_weights(values,endpoints,maturity,decisions.iloc[:1]);assert actual.isna().all().all()
