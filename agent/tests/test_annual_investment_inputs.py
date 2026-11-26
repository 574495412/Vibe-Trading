"""Source identities, exact calendar lags and fixed investment arithmetic."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.annual_investment_inputs import index_annual_operating_filings,index_annual_investment_facts,annual_investment_snapshot,investment_one_year_inputs,TAGS
from src.factors.registry import Registry,RegistryError


def fixture():
    row=dict(accessionNumber='0000000001-23-000001',reportDate='2022-12-31',filingDate='2023-02-01',form='10-K',acceptanceDateTime='2023-02-01T15:00:00Z')
    facts={'facts':{'us-gaap':{tag:{'units':{'USD':[dict(accn=row['accessionNumber'],end=row['reportDate'],filed=row['filingDate'],form='10-K',val=value)]}}for tag,value in zip(TAGS.values(),[120,30,500],strict=True)}}}
    return row,facts


def state(row,facts,asof='2023-02-01T16:00:00Z'):
    return annual_investment_snapshot(index_annual_operating_filings([row]),index_annual_investment_facts(facts),asof=asof)


def test_points_do_not_require_an_unrelated_annual_revenue_start():
    row,facts=fixture();x=state(row,facts)
    assert x['status']=='KNOWN_FIELDS'and x['gross_ppe']=='120'and x['inventory']=='30'and x['assets']=='500'
    assert all(v['status']=='known'for v in x['fields'].values())


def test_availability_one_hour_exact_boundary_and_age():
    row,facts=fixture();assert state(row,facts,'2023-02-01T15:59:59Z')['status']=='UNKNOWN'
    assert state(row,facts)['status']=='KNOWN_FIELDS'
    assert state(row,facts,(pd.Timestamp('2023-02-01T16:00Z')+pd.Timedelta(days=550,seconds=1)).isoformat())['reason']=='stale_latest_annual'


def test_latest_missing_amendment_cannot_rescue_from_previous_report():
    row,facts=fixture();amended=dict(row,accessionNumber='0000000001-23-000002',form='10-K/A',filingDate='2023-03-01',acceptanceDateTime='2023-03-01T15:00:00Z')
    x=annual_investment_snapshot(index_annual_operating_filings([row,amended]),index_annual_investment_facts(facts),asof='2023-03-31T20:00Z')
    assert x['accession']==amended['accessionNumber']and x['gross_ppe']is None


def test_net_ppe_and_cash_capex_are_not_gross_ppe_aliases():
    row,facts=fixture();values=facts['facts']['us-gaap'];original=values.pop(TAGS['gross_ppe'])
    values['PropertyPlantAndEquipmentNet']=deepcopy(original);values['PaymentsToAcquirePropertyPlantAndEquipment']=deepcopy(original)
    x=state(row,facts);assert x['gross_ppe']is None and x['inventory']=='30'


@pytest.mark.parametrize('problem',['duration','wrong_unit','conflict','filed_identity','nan','overflow','underflow'])
def test_bad_source_points_are_unknown(problem):
    row,facts=fixture();node=facts['facts']['us-gaap'][TAGS['gross_ppe']];point=node['units']['USD'][0]
    if problem=='duration':point['start']='2022-01-01'
    if problem=='wrong_unit':node['units']['EUR']=node['units'].pop('USD')
    if problem=='conflict':node['units']['USD'].append(dict(point,val=999))
    if problem=='filed_identity':point['filed']='2023-01-31'
    if problem=='nan':point['val']='NaN'
    if problem=='overflow':point['val']='1e400'
    if problem=='underflow':point['val']='1e-500'
    assert state(row,facts)['gross_ppe']is None


def test_future_facts_do_not_poison_a_known_past_filing():
    row,facts=fixture();old=state(row,facts);changed=deepcopy(facts)
    for field in changed['facts']['us-gaap'].values():field['units']['USD'].append(dict(field['units']['USD'][0],filed='2026-01-01',val=10**30))
    assert state(row,changed)==old


@pytest.mark.parametrize('value',[0,-20])
def test_reported_zero_and_signed_balances_are_not_missing(value):
    row,facts=fixture();facts['facts']['us-gaap'][TAGS['gross_ppe']]['units']['USD'][0]['val']=value
    assert state(row,facts)['gross_ppe']==str(value)


def test_current_assets_are_not_a_substitute_for_lagged_denominator():
    row,facts=fixture();facts['facts']['us-gaap'].pop('Assets');x=state(row,facts)
    assert x['gross_ppe']=='120'and x['inventory']=='30'and x['assets']is None


@pytest.mark.parametrize('age',[True,0,-1,1.5])
def test_invalid_age_rejected(age):
    with pytest.raises(ValueError):annual_investment_snapshot([],{},asof='2023-01-01T00:00Z',max_age_days=age)


def frames():
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2020-12-20',end='2024-01-10');months=pd.period_range('2021-01','2023-06',freq='M')
    dates=pd.DatetimeIndex([cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1]for m in months])
    return {k:pd.DataFrame({'A':np.arange(len(dates),dtype=float)+v},index=dates)for k,v in [('gross_ppe',100),('inventory',20),('assets',500)]}


def test_exact_calendar12_lags_and_no_missing_fill():
    data=frames();decisions=data['gross_ppe'].index[-3:];result=investment_one_year_inputs(data,decisions)
    assert result['fund:investment_gross_ppe_lag12m'].iloc[0,0]==data['gross_ppe'].iloc[-15,0]
    data['gross_ppe'].iloc[-15,0]=np.nan
    assert pd.isna(investment_one_year_inputs(data,decisions)['fund:investment_gross_ppe_lag12m'].iloc[0,0])
    with pytest.raises(ValueError):investment_one_year_inputs({k:v.drop(v.index[5])for k,v in data.items()},decisions)


def test_wrong_month_end_and_axes_are_rejected():
    data=frames();dates=data['gross_ppe'].index[-3:];other=deepcopy(data);other['assets']=other['assets'].rename(columns={'A':'B'})
    with pytest.raises(ValueError):investment_one_year_inputs(other,dates)
    bad={k:v.copy()for k,v in data.items()}
    for v in bad.values():v.index=pd.DatetimeIndex([v.index[0]+pd.Timedelta(days=1),*v.index[1:]])
    with pytest.raises(ValueError):investment_one_year_inputs(bad,dates)


def factor_panel():
    base=pd.DataFrame(0.,index=pd.date_range('2023-01-01',periods=2),columns=['A','B'])
    return {'fund:investment_'+k:base+v for k,v in [('gross_ppe',120),('gross_ppe_lag12m',100),('inventory',30),('inventory_lag12m',20),('assets_lag12m',500)]}


def test_native_registry_negative_source_formula_and_purity():
    data=factor_panel();original=deepcopy(data);r=Registry().compute('core_neg_ppe_inventory_investment_1y',data)
    np.testing.assert_allclose(r,-.06,atol=0,rtol=0)
    for k in data:pd.testing.assert_frame_equal(data[k],original[k],check_exact=True)
    data['fund:investment_inventory'].iloc[0,0]=np.nan
    assert pd.isna(Registry().compute('core_neg_ppe_inventory_investment_1y',data).iloc[0,0])


@pytest.mark.parametrize('denominator',[0,-1,float('inf')])
def test_nonpositive_or_nonfinite_lagged_assets_do_not_create_scores(denominator):
    data=factor_panel();data['fund:investment_assets_lag12m'].iloc[0,0]=denominator
    assert pd.isna(Registry().compute('core_neg_ppe_inventory_investment_1y',data).iloc[0,0])
