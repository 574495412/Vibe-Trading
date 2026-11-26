import copy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.annual_operating_inputs import index_annual_operating_filings,index_annual_operating_facts,annual_operating_snapshot,annual_operating_calendar_lags
from src.factors.registry import Registry,RegistryError
from src.factors.zoo.core.sales_growth_overhead_growth import compute

A='0000000001-23-000001';B='0000000001-22-000001'
def metadata():
    return [dict(accessionNumber=A,reportDate='2022-12-31',filingDate='2023-02-01',acceptanceDateTime='2023-02-01T15:00:00Z',form='10-K')]
def fact(value,**kwargs):
    return dict(accn=A,start='2022-01-01',end='2022-12-31',filed='2023-02-01',form='10-K',val=value,**kwargs)
def facts():
    return dict(facts={'us-gaap':{'Revenues':dict(units={'USD':[fact(150)]}),'SellingGeneralAndAdministrativeExpense':dict(units={'USD':[fact(70)]})}})
def snapshot(raw=None,rows=None,at='2023-03-31T20:00:00Z',**kwargs):
    return annual_operating_snapshot(index_annual_operating_filings(metadata()if rows is None else rows),index_annual_operating_facts(facts()if raw is None else raw),asof=at,**kwargs)

def test_source_pair_and_exact_acceptance_buffer():
    assert snapshot(at='2023-02-01T15:59:59.999999999Z')['reason']=='no_known_annual'
    r=snapshot(at='2023-02-01T16:00:00Z');assert r['status']=='KNOWN_PAIR'and r['sales']=='150'and r['sga']=='70'
    assert r['annual_start']=='2022-01-01'and r['available_at']=='2023-02-01T16:00:00+00:00'

def test_alias_conflict_does_not_select_priority_tag():
    f=facts();f['facts']['us-gaap']['SalesRevenueNet']=dict(units={'USD':[fact(151)]})
    r=snapshot(f);assert r['sales']is None and r['fields']['sales']['status']=='conflict'
    f['facts']['us-gaap']['SalesRevenueNet']['units']['USD'][0]['val']=150
    assert snapshot(f)['sales']=='150'

@pytest.mark.parametrize('value',[0,-10])
def test_literal_signed_and_zero_sga_not_missing(value):
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['val']=value
    assert snapshot(f)['sga']==str(value)

def test_general_admin_component_not_full_sga():
    f=facts();f['facts']['us-gaap']['GeneralAndAdministrativeExpense']=f['facts']['us-gaap'].pop('SellingGeneralAndAdministrativeExpense')
    r=snapshot(f);assert r['sga']is None and r['sales']=='150'

def test_wrong_currency_remains_unknown():
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['EUR']=f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units'].pop('USD')
    r=snapshot(f);assert r['fields']['sga']['status']=='wrong_unit'and r['sga']is None

def test_mismatched_annual_periods_cannot_mix():
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['start']='2022-01-02'
    assert snapshot(f)['reason']=='missing_or_conflicting_annual_start'

def test_quarter_not_annual_substitute():
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['start']='2022-10-01'
    assert snapshot(f)['sga']is None

def test_exact_filed_and_form_required():
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['filed']='2023-02-02'
    assert snapshot(f)['sga']is None
    f=facts();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['form']='10-K/A'
    assert snapshot(f)['sga']is None

@pytest.mark.parametrize('value',[float('nan'),float('inf'),True])
def test_invalid_reported_values_are_unknown(value):
    f=facts();f['facts']['us-gaap']['Revenues']['units']['USD'][0]['val']=value
    assert snapshot(f)['sales']is None

def test_future_raw_fact_same_accession_cannot_poison_past():
    f=facts();later=fact(999);later['filed']='2024-01-01';f['facts']['us-gaap']['Revenues']['units']['USD'].append(later)
    assert snapshot(f)==snapshot()
    assert snapshot(f,at='2024-02-01T21:00:00Z')['sales']is None

def test_new_amendment_missing_fields_invalidates_old():
    rows=metadata();r=dict(rows[0],accessionNumber='0000000001-23-000002',form='10-K/A',filingDate='2023-03-01',acceptanceDateTime='2023-03-01T15:00:00Z');rows.append(r)
    a=snapshot(rows=rows);assert a['accession']==r['accessionNumber']and a['sales']is None
    assert snapshot(rows=rows,at='2023-02-28T21:00:00Z')==snapshot(at='2023-02-28T21:00:00Z')

def test_older_period_late_amendment_does_not_replace_newer_period():
    rows=metadata();rows.append(dict(rows[0],accessionNumber=B,reportDate='2021-12-31',form='10-K/A',filingDate='2023-03-01',acceptanceDateTime='2023-03-01T15:00:00Z'))
    assert snapshot(rows=rows)['accession']==A

def test_unsupported_latest_annual_not_older_rescue():
    rows=metadata();rows[0]['form']='20-F'
    assert snapshot(rows=rows)['reason']=='unsupported_latest_annual_form'

def test_stale_and_invalid_age():
    assert snapshot(at='2025-02-01T21:00:00Z')['reason']=='stale_latest_annual'
    with pytest.raises(ValueError):snapshot(max_age_days=True)

def test_conflicting_metadata_and_naive_clock_rejected():
    rows=metadata();rows.append(dict(rows[0],reportDate='2022-12-30'))
    with pytest.raises(ValueError,match='Conflicting'):index_annual_operating_filings(rows)
    rows=metadata();rows[0]['acceptanceDateTime']='2023-02-01T15:00:00'
    with pytest.raises(ValueError):index_annual_operating_filings(rows)

def test_calendar_month_lags_different_day_labels_and_real_gap():
    dates=pd.to_datetime(['2021-03-31','2022-03-31','2023-03-31','2024-03-28'])
    f=pd.DataFrame(dict(sales=[80.,100.,150.,160.],sga=[40.,50.,70.,90.]),index=dates)
    r=annual_operating_calendar_lags(f,dates[-2:]);assert r.at[dates[-1],'sales_lag12m']==150 and r.at[dates[-1],'sales_lag24m']==100
    gap=annual_operating_calendar_lags(f.drop(dates[1]),dates[-2:]);assert np.isnan(gap.at[dates[-2],'sales_lag12m'])

def test_duplicate_month_snapshots_rejected():
    f=pd.DataFrame(dict(sales=[1.,2.],sga=[1.,2.]),index=pd.to_datetime(['2023-03-30','2023-03-31']))
    with pytest.raises(ValueError,match='One observation'):annual_operating_calendar_lags(f,f.index)

def panel():
    values=[150.,100.,80.,70.,50.,40.];fields=['annual_sales','annual_sales_lag12m','annual_sales_lag24m','annual_sga','annual_sga_lag12m','annual_sga_lag24m']
    return {'fund:'+k:pd.DataFrame({'A':[v]},index=pd.to_datetime(['2023-03-31']))for k,v in zip(fields,values,strict=True)}

def test_registry_exact_source_primary_and_fallback():
    r=Registry();x=panel();a=r.compute('core_sales_growth_overhead_growth',x).iloc[0,0];assert a==pytest.approx((150-90)/90-(70-45)/45)
    x['fund:annual_sales_lag24m'].iloc[0,0]=np.nan
    assert r.compute('core_sales_growth_overhead_growth',x).iloc[0,0]==pytest.approx(.1)

def test_source_primary_zero_mean_uses_declared_fallback():
    x=panel();x['fund:annual_sales_lag24m'].iloc[0,0]=-100.
    assert Registry().compute('core_sales_growth_overhead_growth',x).iloc[0,0]==pytest.approx(.1)

def test_current_unknown_and_zero_fallback_denominator_stay_unknown():
    x=panel();x['fund:annual_sga'].iloc[0,0]=np.nan
    assert np.isnan(compute(x).iloc[0,0])
    x=panel();x['fund:annual_sga_lag24m'].iloc[0,0]=np.nan;x['fund:annual_sga_lag12m'].iloc[0,0]=0
    assert np.isnan(compute(x).iloc[0,0])

def test_factor_requires_identical_axes():
    x=panel();x['fund:annual_sga'].columns=['OTHER']
    with pytest.raises(RegistryError,match='identical index and columns'):Registry().compute('core_sales_growth_overhead_growth',x)
