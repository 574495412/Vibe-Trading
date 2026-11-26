import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals

from src.quantlib.offseason_reversal import OFFSEASON_LAGS,offseason_components,negative_offseason_reversal
from backtest.loaders.momrev_inputs import offseason_monthly_inputs


def returns():
    index=pd.date_range('2010-01-31',periods=90,freq='ME')
    return pd.DataFrame({'A':np.arange(90)/1000.,'B':np.arange(90)/2000.},index=index)


def test_exact_source_lags_and_scalar_reference():
    r=returns();parts=offseason_components(r)
    assert len(OFFSEASON_LAGS)==44 and min(OFFSEASON_LAGS)==12 and max(OFFSEASON_LAGS)==58
    assert not set([23,35,47,59])&set(OFFSEASON_LAGS)
    for t in range(len(r)):
        vals=[r.iloc[t-lag,0]for lag in range(12,60)if(lag+1)%12 and t>=lag]
        assert parts['available_lag_count'].iloc[t,0]==len(vals)
        if vals:assert parts['mean'].iloc[t,0]==pytest.approx(sum(vals)/len(vals))
        else:assert pd.isna(parts['mean'].iloc[t,0])


def test_unknown_not_zero_and_future_prefix_exact():
    r=returns();r.iloc[20,0]=np.nan
    parts=offseason_components(r);assert parts['available_lag_count'].iloc[60,0]==43
    expected=[r.iloc[60-lag,0]for lag in OFFSEASON_LAGS if pd.notna(r.iloc[60-lag,0])]
    assert parts['mean'].iloc[60,0]==pytest.approx(sum(expected)/len(expected))
    changed=r.copy();changed.iloc[61:]*=31
    pd.testing.assert_frame_equal(parts['mean'].iloc[:61],offseason_components(changed)['mean'].iloc[:61],check_exact=True)
    pd.testing.assert_frame_equal(parts['mean'].iloc[:61],offseason_components(r.iloc[:61])['mean'],check_exact=True)


@pytest.mark.parametrize('kind',['gap','duplicate','reverse','tz','infinite','minus_one'])
def test_invalid_calendar_and_returns(kind):
    r=returns()
    if kind=='gap':r=r.drop(r.index[30])
    if kind=='duplicate':r.index=list(r.index[:-1])+[r.index[-2]]
    if kind=='reverse':r=r.iloc[::-1]
    if kind=='tz':r.index=r.index.tz_localize('UTC')
    if kind=='infinite':r.iloc[40,0]=np.inf
    if kind=='minus_one':r.iloc[40,0]=-1.
    with pytest.raises(ValueError):offseason_components(r)


def test_sign_eligibility_identity_and_current_prices():
    r=returns();panel=dict(close=r*0+100.,offseason_monthly_return=r,
        offseason_identity_clear=r.notna(),selection_eligible=r.notna())
    score=negative_offseason_reversal(panel)
    assert score.iloc[-1,0]<0
    panel['offseason_identity_clear'].iloc[-1,0]=False
    assert pd.isna(negative_offseason_reversal(panel).iloc[-1,0])
    panel['offseason_identity_clear'].iloc[-1,0]=True;panel['selection_eligible'].iloc[-1,0]=False
    assert pd.isna(negative_offseason_reversal(panel).iloc[-1,0])


def test_complete_month_owner_and_nonordinary_boundary():
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-01-31')
    index=cal.sessions_in_range('2020-01-02','2026-12-31')
    p=pd.DataFrame({'A':np.exp(np.arange(len(index))/10000.)},index=index)
    b=pd.DataFrame(False,index=index,columns=p.columns)
    periods=index.to_period('M');decisions=index[~periods.duplicated(keep='last')]
    e=pd.DataFrame(True,index=decisions,columns=p.columns)
    result=offseason_monthly_inputs(p,b,decisions,e)
    assert result['panel']['offseason_identity_clear'].all().all()
    event=cal.sessions_in_range('2021-01-01','2021-01-31')[5];b.loc[event,'A']=True
    changed=offseason_monthly_inputs(p,b,decisions,e)
    assert pd.isna(changed['monthly_return'].loc['2021-01','A'])
    assert not changed['identity_clear'].loc['2025-11','A']
    assert changed['identity_clear'].loc['2025-12','A']
    damaged=p.copy();damaged.loc[index[30],'A']=np.nan
    missing=offseason_monthly_inputs(damaged,b,decisions,e)
    assert pd.isna(missing['monthly_close'].loc[index[30].to_period('M'),'A'])
    with pytest.raises(ValueError):offseason_monthly_inputs(p.drop(index[30]),b.drop(index[30]),decisions,e)
