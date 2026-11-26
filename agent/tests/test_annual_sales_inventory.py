"""Literal annual flows/points, source fallback, and future-prefix admission."""
import copy
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.annual_sales_inventory import (
    index_annual_operating_filings,index_annual_sales_inventory_facts,
    annual_sales_inventory_snapshot,annual_sales_inventory_calendar_lags,
)
from src.factors.registry import Registry,RegistryError
from src.factors.zoo.core.sales_growth_inventory_growth import compute
from tests.test_annual_operating_inputs import metadata,fact,facts,A


def raw():
    f=facts();f['facts']['us-gaap']['InventoryNet']={'units':{'USD':[dict(accn=A,end='2022-12-31',filed='2023-02-01',form='10-K',val=50)]}}
    return f


def snapshot(f=None,m=None,at='2023-03-31T20:00:00Z',**kw):
    return annual_sales_inventory_snapshot(index_annual_operating_filings(metadata()if m is None else m),
        index_annual_sales_inventory_facts(raw()if f is None else f),asof=at,**kw)


def test_exact_annual_sales_and_inventory_point_and_buffer():
    assert snapshot(at='2023-02-01T15:59:59Z')['reason']=='no_known_annual'
    r=snapshot(at='2023-02-01T16:00:00Z')
    assert r['status']=='KNOWN_PAIR' and r['sales']=='150' and r['inventory']=='50'
    assert set(r['fields'])=={'sales','inventory'} and 'sga' not in r
    assert r['annual_start']=='2022-01-01'


def test_sga_conflict_cannot_poison_sales_inventory_pair():
    f=raw();f['facts']['us-gaap']['SellingGeneralAndAdministrativeExpense']['units']['USD'][0]['start']='2022-01-02'
    assert snapshot(f)==snapshot()


@pytest.mark.parametrize('value',[0,-5])
def test_finite_literal_zero_and_signed_inventory_not_filled_or_flipped(value):
    f=raw();f['facts']['us-gaap']['InventoryNet']['units']['USD'][0]['val']=value
    assert snapshot(f)['inventory']==str(value)


@pytest.mark.parametrize('change',[
    dict(start='2022-01-01'),dict(end='2021-12-31'),dict(accn='0000000001-22-000001'),
    dict(form='10-K/A'),dict(filed='2023-02-02'),dict(val=True),dict(val=float('nan')),dict(val=float('inf')),
])
def test_invalid_point_period_identity_or_value_is_unknown(change):
    f=raw();f['facts']['us-gaap']['InventoryNet']['units']['USD'][0].update(change)
    assert snapshot(f)['inventory'] is None


def test_no_missing_component_zero_or_wrong_currency_substitution():
    f=raw();tag=f['facts']['us-gaap'].pop('InventoryNet');f['facts']['us-gaap']['InventoryFinishedGoodsNetOfReserves']=tag
    assert snapshot(f)['inventory'] is None
    f=raw();u=f['facts']['us-gaap']['InventoryNet']['units'];u['EUR']=u.pop('USD')
    assert snapshot(f)['fields']['inventory']['status']=='wrong_unit'


def test_conflicting_point_and_revenue_aliases_are_unknown():
    f=raw();rows=f['facts']['us-gaap']['InventoryNet']['units']['USD'];rows.append(dict(rows[0],val=51))
    assert snapshot(f)['fields']['inventory']['status']=='conflict'
    f=raw();f['facts']['us-gaap']['SalesRevenueNet']={'units':{'USD':[fact(151)]}}
    assert snapshot(f)['sales'] is None


def test_latest_missing_amendment_does_not_carry_old_fields():
    m=metadata();m.append(dict(m[0],accessionNumber='0000000001-23-000002',form='10-K/A',filingDate='2023-03-01',acceptanceDateTime='2023-03-01T15:00:00Z'))
    r=snapshot(m=m);assert r['accession']==m[-1]['accessionNumber'] and r['inventory'] is None and r['sales'] is None


def test_actual_future_fact_mutation_and_truncation_preserve_past():
    f=raw();rows=f['facts']['us-gaap']['InventoryNet']['units']['USD'];rows.append(dict(rows[0],val=999999,filed='2024-01-01'))
    assert snapshot(f)==snapshot()
    assert snapshot(f,at='2024-02-01T21:00:00Z')['inventory'] is None


def test_unsupported_stale_and_invalid_age_contracts():
    assert snapshot(at='2025-03-31T20:00:00Z')['reason']=='stale_latest_annual'
    m=metadata();m[0]['form']='20-F';assert snapshot(m=m)['reason']=='unsupported_latest_annual_form'
    with pytest.raises(ValueError):snapshot(max_age_days=True)


def test_calendar_lags_keep_exact_month_gaps_and_nonuniform_end_dates():
    d=pd.to_datetime(['2021-03-31','2022-03-31','2023-03-31','2024-03-28'])
    x=pd.DataFrame({'sales':[80.,100.,150.,200.],'inventory':[40.,50.,60.,80.]},index=d)
    r=annual_sales_inventory_calendar_lags(x,d[-2:]);assert r.at[d[-1],'sales_lag12m']==150
    r=annual_sales_inventory_calendar_lags(x.drop(d[1]),d[-2:]);assert np.isnan(r.at[d[-2],'inventory_lag12m'])
    x.index=pd.to_datetime(['2021-03-30','2021-03-31','2023-03-31','2024-03-28'])
    with pytest.raises(ValueError,match='One observation'):annual_sales_inventory_calendar_lags(x,d[-2:])


def panel():
    names=['annual_sales','annual_sales_lag12m','annual_sales_lag24m','annual_inventory','annual_inventory_lag12m','annual_inventory_lag24m']
    return {'fund:'+k:pd.DataFrame({'A':[v]},index=pd.to_datetime(['2023-03-31']))for k,v in zip(names,[150.,100.,80.,70.,50.,40.],strict=True)}


def test_registry_source_primary_and_nullable24month_fallback():
    r=Registry();x=panel();assert r.compute('core_sales_growth_inventory_growth',x).iloc[0,0]==pytest.approx((150-90)/90-(70-45)/45)
    x['fund:annual_inventory_lag24m'].iloc[0,0]=np.nan
    assert r.compute('core_sales_growth_inventory_growth',x).iloc[0,0]==pytest.approx(.1)
    assert np.isnan(x['fund:annual_inventory_lag24m'].iloc[0,0])


def test_zero_mean_primary_uses_source_fallback_but_zero_lag12_remains_unknown():
    x=panel();x['fund:annual_inventory_lag24m'].iloc[0,0]=-50.
    assert Registry().compute('core_sales_growth_inventory_growth',x).iloc[0,0]==pytest.approx(.1)
    x['fund:annual_inventory_lag12m'].iloc[0,0]=0.;x['fund:annual_inventory_lag24m'].iloc[0,0]=np.nan
    assert np.isnan(compute(x).iloc[0,0])


def test_axes_and_future_prefix_contract():
    x=panel();bad=copy.deepcopy(x);bad['fund:annual_inventory'].columns=['OTHER']
    with pytest.raises(RegistryError,match='identical index and columns'):Registry().compute('core_sales_growth_inventory_growth',bad)
    original=compute(x);later={k:pd.concat([f,pd.DataFrame({'A':[99999.]},index=pd.to_datetime(['2024-03-28']))])for k,f in x.items()}
    pd.testing.assert_frame_equal(compute(later).loc[original.index],original)
