"""Literal liability identity,disclosure chronology and independent zero guards."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.sec_market_leverage import TAG,index_annual_liabilities,admit_annual_liabilities
from src.factors.registry import Registry

@pytest.fixture
def data():
    a=dict(accession='0000000001-25-000001',form='10-K',annual_start='2024-01-01',period_end='2024-12-31',available_at='2025-02-15T13:00:00+00:00',annual_start_conflict=False)
    row=dict(accn=a['accession'],form='10-K',end=a['period_end'],filed='2025-02-15',val=400)
    return a,dict(facts={'us-gaap':{TAG:dict(units={'USD':[row]})}})

def admit(data,**kwargs):
    a,s=data
    return admit_annual_liabilities(a,index_annual_liabilities(s),asof=kwargs.pop('asof','2025-03-31T20:00:00+00:00'),**kwargs)

def test_literal_positive_and_explicit_zero_are_known(data):
    assert admit(data)['value']=='400'
    data[1]['facts']['us-gaap'][TAG]['units']['USD'][0]['val']=0
    assert admit(data)['value']=='0'

def test_equal_duplicate_vs_conflicting_value(data):
    r=data[1]['facts']['us-gaap'][TAG]['units']['USD'];r.append(dict(r[0]))
    assert admit(data)['status']=='KNOWN_REPORTED_LIABILITIES'
    r[-1]['val']=401;assert admit(data)['status']=='UNKNOWN'

def test_latest_amendment_missing_value_does_not_reuse_older_filing(data):
    data[0].update(accession='0000000001-25-000002',form='10-K/A')
    assert admit(data)['status']=='UNKNOWN'

@pytest.mark.parametrize('case',['missing','wrong_tag','currency','duration','wrong_end','wrong_form','negative','nonfinite','overflow','underflow','annual_conflict'])
def test_invalid_inputs_are_not_inferred_from_assets_or_debt(data,case):
    a,s=data;f=s['facts']['us-gaap'];units=f[TAG]['units'];r=units['USD'][0]
    if case=='missing':del f[TAG]
    if case=='wrong_tag':f['LiabilitiesCurrent']=f.pop(TAG)
    if case=='currency':units['EUR']=units.pop('USD')
    if case=='duration':r['start']='2024-01-01'
    if case=='wrong_end':r['end']='2023-12-31'
    if case=='wrong_form':a['form']='10-Q'
    if case=='negative':r['val']=-1
    if case=='nonfinite':r['val']='NaN'
    if case=='overflow':r['val']='1e999'
    if case=='underflow':r['val']='1e-999'
    if case=='annual_conflict':a['annual_start_conflict']=True
    assert admit(data)['status']=='UNKNOWN'

@pytest.mark.parametrize('at',['2025-02-15T12:59:59.999999999+00:00','2027-03-31T20:00:00+00:00'])
def test_future_or_stale_annual_unknown(data,at):assert admit(data,asof=at)['status']=='UNKNOWN'

def test_exact_clock_and_actual_future_raw_row_perturbation(data):
    assert admit(data,asof=data[0]['available_at'])['value']=='400'
    expected=admit(data);changed=deepcopy(data);r=changed[1]['facts']['us-gaap'][TAG]['units']['USD']
    r.append(dict(r[0],filed='2025-05-01',val=99999))
    assert admit(changed)==expected

def test_invalid_clock_and_age_raise(data):
    with pytest.raises(ValueError):admit(data,asof='2025-03-31')
    with pytest.raises(ValueError):admit(data,max_age_days=0)

def test_registry_direction_and_unknowns():
    p={'fund:annual_total_liabilities':pd.DataFrame([[400.,0.,-1.,np.nan]]),
       'fund:reported_market_proxy':pd.DataFrame([[1000.,1000.,1000.,1000.]])}
    r=Registry().compute('core_market_leverage_proxy',p)
    np.testing.assert_allclose(r.iloc[0,:2],[.4,0.]);assert r.iloc[0,2:].isna().all()
    p['fund:reported_market_proxy'].iloc[0,0]=0
    assert pd.isna(Registry().compute('core_market_leverage_proxy',p).iloc[0,0])
