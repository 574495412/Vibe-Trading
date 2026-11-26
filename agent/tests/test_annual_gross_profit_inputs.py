from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.annual_gross_profit_inputs import (
    index_annual_operating_filings,index_annual_gross_profit_facts,
    annual_gross_profit_snapshot,admitted_source_sic,
)
from src.factors.registry import Registry


def fixture():
    meta=[dict(form='10-K',accessionNumber='0000000001-23-000001',reportDate='2022-12-31',
        filingDate='2023-02-01',acceptanceDateTime='2023-02-01T12:00:00Z')]
    base=dict(accn=meta[0]['accessionNumber'],end='2022-12-31',form='10-K',filed='2023-02-01')
    def duration(value):return {**base,'start':'2022-01-01','val':value}
    gaap={'Revenues':dict(units={'USD':[duration(120)]}),
        'CostOfRevenue':dict(units={'USD':[duration(80)]}),
        'Assets':dict(units={'USD':[{**base,'val':200}]})}
    return meta,{'facts':{'us-gaap':gaap}}


def snapshot(meta,facts,asof='2023-03-31T20:00:00Z'):
    return annual_gross_profit_snapshot(index_annual_operating_filings(meta),
        index_annual_gross_profit_facts(facts),asof=asof)


def test_source_same_annual_fields_without_literal_grossprofit_or_sga():
    meta,facts=fixture();result=snapshot(meta,facts)
    assert result['status']=='KNOWN_FIELDS'
    assert [result[k]for k in ['sales','cogs','assets']]==['120','80','200']
    frame=pd.DataFrame([[1.]],index=pd.to_datetime(['2023-03-31']),columns=['A.US'])
    raw=Registry().compute('core_source_gross_profitability',{
        'fund:gp_sales':frame*120,'fund:gp_cogs':frame*80,'fund:gp_assets':frame*200,'gp_source_sic':frame*3571})
    assert raw.iloc[0,0]==pytest.approx(.2)
    facts['facts']['us-gaap']['GrossProfit']={'units':{'USD':[{'val':999}]}}
    facts['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']={'units':{'USD':[{'start':'bad','val':True}]}}
    assert snapshot(meta,facts)==result


def test_latest_missing_cost_is_not_zero_or_old_annual():
    meta,facts=fixture();old=deepcopy(meta[0]);old.update(accessionNumber='0000000001-22-000001',
        reportDate='2021-12-31',filingDate='2022-02-01',acceptanceDateTime='2022-02-01T12:00:00Z')
    meta.insert(0,old);facts['facts']['us-gaap'].pop('CostOfRevenue')
    result=snapshot(meta,facts)
    assert result['accession']=='0000000001-23-000001' and result['cogs']is None
    assert result['sales']=='120' and result['assets']=='200'


def test_revenue_alias_conflict_not_priority_fallback():
    meta,facts=fixture();facts['facts']['us-gaap']['SalesRevenueNet']=deepcopy(facts['facts']['us-gaap']['Revenues'])
    facts['facts']['us-gaap']['SalesRevenueNet']['units']['USD'][0]['val']=121
    result=snapshot(meta,facts);assert result['sales']is None
    assert result['fields']['sales']['status']=='conflict'


@pytest.mark.parametrize('bad',[True,'invalid',float('inf')])
def test_invalid_cost_not_missing_zero(bad):
    meta,facts=fixture();facts['facts']['us-gaap']['CostOfRevenue']['units']['USD'][0]['val']=bad
    assert snapshot(meta,facts)['cogs']is None


@pytest.mark.parametrize('change',[
    {'filed':'2023-02-02'},{'start':'2022-02-01'},{'start':'2022-10-01'},{'end':'2021-12-31'},
    {'accn':'0000000001-22-000001'},{'form':'10-K/A'}])
def test_cost_must_share_current_annual_identity_and_interval(change):
    meta,facts=fixture();facts['facts']['us-gaap']['CostOfRevenue']['units']['USD'][0].update(change)
    assert snapshot(meta,facts)['cogs']is None


def test_wrong_unit_and_duration_assets_not_admitted():
    meta,facts=fixture();facts['facts']['us-gaap']['CostOfRevenue']['units']['EUR']=facts['facts']['us-gaap']['CostOfRevenue']['units'].pop('USD')
    assert snapshot(meta,facts)['fields']['cogs']['status']=='wrong_unit'
    meta,facts=fixture();facts['facts']['us-gaap']['Assets']['units']['USD'][0]['start']='2022-01-01'
    assert snapshot(meta,facts)['assets']is None


def test_source_signed_sales_cost_and_observed_zero_retained():
    meta,facts=fixture();facts['facts']['us-gaap']['Revenues']['units']['USD'][0]['val']=0
    facts['facts']['us-gaap']['CostOfRevenue']['units']['USD'][0]['val']=-1
    result=snapshot(meta,facts);assert result['sales']=='0' and result['cogs']=='-1'


def test_exact_acceptance_buffer_and_stale_annual():
    meta,facts=fixture();assert snapshot(meta,facts,'2023-02-01T12:59:59Z')['sales']is None
    assert snapshot(meta,facts,'2023-02-01T13:00:00Z')['sales']=='120'
    assert snapshot(meta,facts,'2025-01-01T13:00:00Z')['reason']=='stale_latest_annual'


def test_future_fact_and_metadata_cannot_change_past_state():
    meta,facts=fixture();original=snapshot(meta,facts)
    for tag in facts['facts']['us-gaap'].values():
        changed=deepcopy(tag['units']['USD'][0]);changed.update(filed='2025-01-01',val=10**30)
        tag['units']['USD'].append(changed)
    new=deepcopy(meta[0]);new.update(accessionNumber='0000000001-24-000001',reportDate='2023-12-31',
        filingDate='2024-02-01',acceptanceDateTime='2024-02-01T12:00:00Z');meta.append(new)
    assert snapshot(meta,facts)==original


@pytest.mark.parametrize('sic,known', [('5999',True),('6000',False),('6999',False),('7000',True)])
def test_exact_source_financial_boundary_in_registry(sic,known):
    frame=pd.DataFrame(np.ones((2,2)),index=pd.date_range('2023-01-31',periods=2,freq='ME'),columns=['A','B'])
    args={'fund:gp_sales':frame*120,'fund:gp_cogs':frame*80,'fund:gp_assets':frame*200,'gp_source_sic':frame*float(sic)}
    # Keep another stock admitted so the native >95%NaN global guard stays meaningful.
    args['gp_source_sic'].loc[:,'B']=3571
    result=Registry().compute('core_source_gross_profitability',args)
    assert result.A.notna().all()==known


def test_dated_header_identity_and_unknown_sic():
    header=dict(cik='0000000001',sic='3571',available_at='2023-02-01T13:00:00Z',unknown_reason=None)
    assert admitted_source_sic(header,issuer_cik='0000000001',asof='2023-02-01T12:59:59Z')is None
    assert admitted_source_sic(header,issuer_cik='0000000001',asof='2023-02-01T13:00:00Z')==3571
    with pytest.raises(ValueError):admitted_source_sic(header,issuer_cik='0000000002',asof='2023-03-01T00:00:00Z')
