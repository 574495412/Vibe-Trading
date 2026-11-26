"""Fiscal-year identity, disclosure clocks and reported-zero economic guards."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.sec_capex_growth import index_reported_capex_facts,admit_annual_capex_growth,TAG
from src.factors.registry import Registry


@pytest.fixture
def data():
    accession='0000000001-25-000001'
    annual=dict(accession=accession,form='10-K',annual_start='2024-01-01',period_end='2024-12-31',
        available_at='2025-02-15T13:00:00+00:00',annual_start_conflict=False)
    rows=[dict(accn=accession,form='10-K',start=f'{year}-01-01',end=f'{year}-12-31',
        filed='2025-02-15',val=value)for year,value in [(2024,150),(2023,80),(2022,100)]]
    source=dict(facts={'us-gaap':{TAG:dict(units={'USD':rows})}})
    return annual,source


def admit(data,**kwargs):
    annual,source=data
    return admit_annual_capex_growth(annual,index_reported_capex_facts(source),
        asof=kwargs.pop('asof','2025-03-31T20:00:00+00:00'),**kwargs)


def test_same_selected_filing_recovers_three_year_cashflows(data):
    got=admit(data);assert got['status']=='KNOWN_REPORTED_CAPEX'
    assert [float(got['fields'][name]['value'])for name in ['current','lag1','lag2']]==[150,80,100]
    assert got['periods']==[('2024-01-01','2024-12-31'),('2023-01-01','2023-12-31'),('2022-01-01','2022-12-31')]


def test_registry_negative_growth_direction_and_real_zero(data):
    p={'fund:annual_reported_capex':pd.DataFrame([[150.,0.,100.]],columns=['A','B','C']),
       'fund:reported_capex_lag2y':pd.DataFrame([[100.,100.,100.]],columns=['A','B','C'])}
    got=Registry().compute('core_neg_capex_growth_2y',p)
    np.testing.assert_allclose(got,[[-.5,1.,0.]])
    data[1]['facts']['us-gaap'][TAG]['units']['USD'][0]['val']=0
    assert admit(data)['fields']['current']['value']=='0'


def test_52_53_week_fiscal_chain_does_not_guess_two_calendar_years(data):
    a,s=data;rows=s['facts']['us-gaap'][TAG]['units']['USD']
    spans=[('2023-12-31','2024-12-28'),('2023-01-01','2023-12-30'),('2021-12-26','2022-12-31')]
    a.update(annual_start=spans[0][0],period_end=spans[0][1])
    for row,(start,end)in zip(rows,spans):row.update(start=start,end=end)
    assert admit(data)['status']=='KNOWN_REPORTED_CAPEX'
    assert admit(data)['fields']['lag2']['start']=='2021-12-26'


def test_latest_amendment_missing_fields_never_reuses_older_filing(data):
    data[0].update(accession='0000000001-25-000002',form='10-K/A')
    assert admit(data)['status']=='UNKNOWN'


def test_missing_intermediate_year_is_not_compressed_or_filled(data):
    data[1]['facts']['us-gaap'][TAG]['units']['USD'].pop(1)
    assert admit(data)['reason']=='missing_or_ambiguous_lag1_annual_period'


def test_duplicate_equal_values_admitted_but_conflicting_values_unknown(data):
    rows=data[1]['facts']['us-gaap'][TAG]['units']['USD'];rows.append(dict(rows[0]))
    assert admit(data)['status']=='KNOWN_REPORTED_CAPEX'
    rows[-1]['val']=151
    assert admit(data)['status']=='UNKNOWN'


def test_ambiguous_annual_start_for_same_prior_end_is_unknown(data):
    rows=data[1]['facts']['us-gaap'][TAG]['units']['USD'];rows.append(dict(rows[1],start='2023-01-02'))
    assert admit(data)['reason']=='missing_or_ambiguous_lag1_annual_period'


def test_future_file_rows_removed_or_perturbed_do_not_change_known_input(data):
    base=admit(data);changed=deepcopy(data);rows=changed[1]['facts']['us-gaap'][TAG]['units']['USD']
    rows.append(dict(rows[0],filed='2025-05-01',val=9999999))
    assert admit(changed)==base


@pytest.mark.parametrize('case',['missing','wrong_unit','negative','zero_denominator','nonfinite','underflow','wrong_tag','wrong_form'])
def test_invalid_reported_inputs_do_not_become_zero_or_ppe_proxy(data,case):
    a,s=data;unit=s['facts']['us-gaap'][TAG]['units'];rows=unit['USD']
    if case=='missing':rows.pop(0)
    if case=='wrong_unit':unit['EUR']=unit.pop('USD')
    if case=='negative':rows[0]['val']=-1
    if case=='zero_denominator':rows[2]['val']=0
    if case=='nonfinite':rows[0]['val']='NaN'
    if case=='underflow':rows[0]['val']='1e-999'
    if case=='wrong_tag':s['facts']['us-gaap']['PropertyPlantAndEquipmentNet']=s['facts']['us-gaap'].pop(TAG)
    if case=='wrong_form':a['form']='10-Q'
    assert admit(data)['status']=='UNKNOWN'


@pytest.mark.parametrize('asof',['2025-02-15T12:59:59+00:00','2027-03-31T20:00:00+00:00'])
def test_future_or_stale_selected_disclosure_unknown(data,asof):
    assert admit(data,asof=asof)['status']=='UNKNOWN'


def test_clock_and_age_validation(data):
    with pytest.raises(ValueError):admit(data,asof='2025-03-31')
    with pytest.raises(ValueError):admit(data,max_age_days=0)
