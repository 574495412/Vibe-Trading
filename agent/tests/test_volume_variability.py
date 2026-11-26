import numpy as np
import pandas as pd
import pytest
from src.quantlib.volume_variability import volume_variability
from src.factors.registry import Registry

def sample():
    return pd.DataFrame({'A':np.arange(60,dtype=float),'B':np.zeros(60)},index=pd.date_range('2010-01-31',periods=60,freq='ME'))

def test_source_minimum_window_and_sample_sd_not_variance():
    f=sample();r=volume_variability(f)
    assert r['sd'].iloc[:23].isna().all().all()
    assert r['sd'].iloc[23,0]==pytest.approx(np.std(np.arange(24),ddof=1))
    assert r['sd'].iloc[50,0]==pytest.approx(np.std(np.arange(15,51),ddof=1))
    assert r['sd'].iloc[-1,1]==0

def test_unknown_month_skips_without_compressing_calendar():
    f=sample();f.iloc[20:33,0]=np.nan;r=volume_variability(f)
    assert r['finite_months'].iloc[35,0]==23 and np.isnan(r['sd'].iloc[35,0])
    f.iloc[32,0]=32;r=volume_variability(f)
    assert r['finite_months'].iloc[35,0]==24
    assert r['sd'].iloc[35,0]==pytest.approx(f.iloc[:36,0].std(ddof=1))

def test_nullable_current_observation_and_registry_direction():
    f=sample();f.iloc[-1,0]=np.nan
    r=Registry().compute('core_neg_monthly_volume_sd36',{'volume':f})
    assert r.iloc[-1,0]==pytest.approx(-f.iloc[-36:,0].std(ddof=1))
    assert r.iloc[-1,1]==0

def test_actual_future_and_prefix_invariance():
    f=sample();original=volume_variability(f);changed=f.copy();changed.iloc[41:]*=999
    altered=volume_variability(changed);short=volume_variability(f.iloc[:41])
    for key in ['sd','finite_months']:
        pd.testing.assert_frame_equal(original[key].iloc[:41],altered[key].iloc[:41],check_exact=True)
        pd.testing.assert_frame_equal(original[key].iloc[:41],short[key],check_exact=True)

def test_raw_sd_unit_scaling_differs_from_normalized_trend():
    f=sample();scaled=f*1000
    a,b=volume_variability(f)['sd'],volume_variability(scaled)['sd']
    np.testing.assert_allclose(b.to_numpy(),a.to_numpy()*1000,rtol=1e-14,equal_nan=True)

@pytest.mark.parametrize('column,frequency',[('volume',['1d']),('volume',['1M','1d']),('close',['1M'])])
def test_nullable_extension_does_not_admit_daily_volume_or_prices(column,frequency):
    from src.factors.registry import AlphaMeta
    from pydantic import ValidationError
    meta=Registry().get('core_neg_monthly_volume_sd36').meta.copy()
    meta.update(columns_required=[column],nullable_columns=[column],frequency=frequency)
    with pytest.raises(ValidationError):AlphaMeta.model_validate(meta)

def test_nullable_monthly_volume_still_needs_presence_and_axes():
    from src.factors.registry import SkipAlpha
    with pytest.raises(SkipAlpha):Registry().compute('core_neg_monthly_volume_sd36',{})

@pytest.mark.parametrize('mode',['negative','infinity','gap','duplicate','timezone','daily'])
def test_invalid_inputs(mode):
    f=sample()
    if mode=='negative':f.iloc[10,0]=-1
    elif mode=='infinity':f.iloc[10,0]=np.inf
    elif mode=='gap':f=f.drop(f.index[10])
    elif mode=='duplicate':f.index=pd.DatetimeIndex([f.index[0]]*len(f))
    elif mode=='timezone':f.index=f.index.tz_localize('UTC')
    elif mode=='daily':f.index=pd.date_range('2020-01-01',periods=len(f))
    with pytest.raises(ValueError):volume_variability(f)
