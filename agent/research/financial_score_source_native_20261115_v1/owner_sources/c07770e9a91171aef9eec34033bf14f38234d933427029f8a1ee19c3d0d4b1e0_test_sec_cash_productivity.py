"""Cash/investment semantic identity and causal filing admission guards."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.sec_cash_productivity import TAGS,index_cash_productivity_facts,admit_annual_cash_productivity
from src.factors.registry import Registry

@pytest.fixture
def data():
    a=dict(accession='0000000001-25-000001',form='10-K',annual_start='2024-01-01',period_end='2024-12-31',available_at='2025-02-15T13:00:00+00:00',annual_start_conflict=False)
    def field(value):return dict(units={'USD':[dict(accn=a['accession'],form='10-K',end=a['period_end'],filed='2025-02-15',val=value)]})
    return a,dict(facts={'us-gaap':{TAGS[0]:field(1000),TAGS[1]:field(150),TAGS[2]:field(100),TAGS[3]:field(50)}})

def admit(data,**kwargs):
    a,s=data
    return admit_annual_cash_productivity(a,index_cash_productivity_facts(s),asof=kwargs.pop('asof','2025-03-31T20:00:00+00:00'),**kwargs)

def test_combined_and_exact_component_identity(data):
    r=admit(data);assert r['status']=='KNOWN_REPORTED_CASH_PRODUCTIVITY_INPUTS'
    assert r['assets_value']=='1000'and r['cash_investments_value']=='150'and r['cash_method']=='literal_combined_tag'
    del data[1]['facts']['us-gaap'][TAGS[1]]
    assert admit(data)['cash_method']=='two_explicit_disjoint_components'

def test_explicit_zero_component_is_valid_but_absence_is_not_zero(data):
    facts=data[1]['facts']['us-gaap'];del facts[TAGS[1]];facts[TAGS[3]]['units']['USD'][0]['val']=0
    assert admit(data)['cash_investments_value']=='100'
    del facts[TAGS[3]];assert admit(data)['status']=='UNKNOWN'

def test_combined_is_sufficient_without_inventing_missing_components(data):
    del data[1]['facts']['us-gaap'][TAGS[3]]
    assert admit(data)['cash_investments_value']=='150'

def test_combined_invalid_or_disagrees_never_falls_back(data):
    facts=data[1]['facts']['us-gaap'];facts[TAGS[1]]['units']['USD'][0]['val']=151
    assert admit(data)['reason']=='combined_components_disagree'
    facts[TAGS[1]]['units']['USD'][0]['val']='NaN'
    assert admit(data)['reason']=='invalid_combined_cash_investments'

def test_missing_selected_amendment_never_uses_older_filing(data):
    data[0].update(accession='0000000001-25-000002',form='10-K/A')
    assert admit(data)['status']=='UNKNOWN'

@pytest.mark.parametrize('case',['currency','duration','conflict','zero_assets','negative','zero_cash','cash_exceeds_assets','underflow','overflow','wrong_form','wrong_end'])
def test_bad_inputs_remain_unknown(data,case):
    a,s=data;f=s['facts']['us-gaap'];rows=f[TAGS[1]]['units']['USD']
    if case=='currency':f[TAGS[1]]['units']['EUR']=f[TAGS[1]]['units'].pop('USD')
    if case=='duration':rows[0]['start']='2024-01-01'
    if case=='conflict':rows.append(dict(rows[0],val=151))
    if case=='zero_assets':f[TAGS[0]]['units']['USD'][0]['val']=0
    if case=='negative':rows[0]['val']=-1
    if case=='zero_cash':
        for tag in TAGS[1:]:f[tag]['units']['USD'][0]['val']=0
    if case=='cash_exceeds_assets':
        del f[TAGS[2]];del f[TAGS[3]];rows[0]['val']=1001
    if case=='underflow':rows[0]['val']='1e-999'
    if case=='overflow':rows[0]['val']='1e999'
    if case=='wrong_form':a['form']='10-Q'
    if case=='wrong_end':
        for tag in TAGS[1:]:f[tag]['units']['USD'][0]['end']='2023-12-31'
    assert admit(data)['status']=='UNKNOWN'

@pytest.mark.parametrize('at',['2025-02-15T12:59:59.999999999+00:00','2027-03-31T20:00:00+00:00'])
def test_future_and_stale_disclosure_rejected(data,at):assert admit(data,asof=at)['status']=='UNKNOWN'

def test_exact_boundary_and_future_file_perturbations(data):
    assert admit(data,asof=data[0]['available_at'])['status']=='KNOWN_REPORTED_CASH_PRODUCTIVITY_INPUTS'
    expected=admit(data);changed=deepcopy(data)
    changed[1]['facts']['us-gaap'][TAGS[1]]['units']['USD'].append(dict(changed[1]['facts']['us-gaap'][TAGS[1]]['units']['USD'][0],filed='2025-05-01',val=999999))
    assert admit(changed)==expected

def test_naive_clock_and_invalid_age_raise(data):
    with pytest.raises(ValueError):admit(data,asof='2025-03-31')
    with pytest.raises(ValueError):admit(data,max_age_days=False)

def test_registry_direction_denominator_and_axis_guards():
    p={k:pd.DataFrame([v],columns=list('ABCD'))for k,v in {
        'fund:annual_total_assets':[1000,1000,1000,1000],
        'fund:annual_cash_shortterm_investments':[100,100,0,1001],
        'fund:reported_market_proxy':[2000,500,2000,2000]}.items()}
    r=Registry().compute('core_cash_productivity_market_proxy',p)
    np.testing.assert_allclose(r.iloc[0,:2],[-10,5]);assert r.iloc[0,2:].isna().all()
    p['fund:reported_market_proxy']=p['fund:reported_market_proxy'].rename(columns={'D':'E'})
    with pytest.raises(Exception,match='identical'):Registry().compute('core_cash_productivity_market_proxy',p)
