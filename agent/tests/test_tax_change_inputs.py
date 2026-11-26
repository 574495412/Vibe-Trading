"""Quarter tax identity,signed values,annual assets and exact calendar labels."""
from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.sec_tax_change import quarterly_tax_records,select_tax_snapshot,index_annual_asset_facts,selected_annual_assets_snapshot,calendar_tax_change_inputs
from backtest.loaders.next_month_price_labels import calendar_month_price_returns,next_month_price_returns
from src.factors.registry import Registry


def fixture():
    acc='0000000001-24-000001'
    meta=[dict(accessionNumber=acc,form='10-Q',reportDate='2024-03-31',filingDate='2024-04-20',acceptanceDateTime='2024-04-20T20:00:00Z')]
    row=dict(accn=acc,form='10-Q',start='2024-01-01',end='2024-03-31',filed='2024-04-20',val=20)
    return meta,{'IncomeTaxExpenseBenefit':{'units':{'USD':[row]}}}


@pytest.mark.parametrize('value',[20,0,-20])
def test_literal_quarter_signed_tax_and_clock(value):
    meta,gaap=fixture();gaap['IncomeTaxExpenseBenefit']['units']['USD'][0]['val']=value
    records=quarterly_tax_records(meta,gaap)
    assert select_tax_snapshot(records,'2024-04-20T20:30:00Z')['value']is None
    assert select_tax_snapshot(records,'2024-05-01T20:00:00Z')['value']==str(value)
    assert select_tax_snapshot(records,'2025-01-01T20:00:00Z')['value']is None


@pytest.mark.parametrize('problem',['unit','filed','form','annual','bool','conflict','missing'])
def test_no_quarter_proxy_or_zero_fill(problem):
    m,g=fixture();node=g['IncomeTaxExpenseBenefit'];row=node['units']['USD'][0]
    if problem=='unit':node['units']['HKD']=node['units'].pop('USD')
    elif problem=='filed':row['filed']='2024-04-21'
    elif problem=='form':row['form']='10-K'
    elif problem=='annual':row['start']='2023-04-01'
    elif problem=='bool':row['val']=True
    elif problem=='conflict':node['units']['USD'].append(dict(row,val=30))
    else:g={}
    assert select_tax_snapshot(quarterly_tax_records(m,g),'2024-05-01T20:00:00Z')['value']is None


def test_new_missing_quarter_invalidates_and_no_synthetic_Q4():
    m,g=fixture();a=quarterly_tax_records(m,g)
    new=dict(m[0],accessionNumber='0000000001-24-000002',reportDate='2024-06-30',filingDate='2024-07-20',acceptanceDateTime='2024-07-20T20:00:00Z')
    assert select_tax_snapshot(quarterly_tax_records(m+[new],g),'2024-08-01T20:00:00Z')['value']is None
    annual=dict(new,form='10-K',reportDate='2024-12-31',filingDate='2025-02-01',acceptanceDateTime='2025-02-01T20:00:00Z')
    assert quarterly_tax_records(m+[annual],g)==a


def test_annual_exact_point_assets():
    meta,gaap=fixture();selected=dict(accession=meta[0]['accessionNumber'],form='10-K',period_end='2023-12-31',filed='2024-02-01',available_at='2024-02-01T21:00:00Z')
    row=dict(accn=selected['accession'],form='10-K',end='2023-12-31',filed='2024-02-01',val=1000)
    facts={'facts':{'us-gaap':{'Assets':{'units':{'USD':[row]}}}}}
    assert selected_annual_assets_snapshot(selected,index_annual_asset_facts(facts),asof='2024-03-01T21:00:00Z')['value']=='1000'
    for problem in ['start','filed','conflict','negative']:
        changed=deepcopy(facts);r=changed['facts']['us-gaap']['Assets']['units']['USD'][0]
        if problem=='start':r['start']='2023-01-01'
        elif problem=='filed':r['filed']='2024-02-02'
        elif problem=='negative':r['val']=-1
        else:changed['facts']['us-gaap']['Assets']['units']['USD'].append(dict(r,val=2000))
        assert selected_annual_assets_snapshot(selected,index_annual_asset_facts(changed),asof='2024-03-01T21:00:00Z')['value']is None


def monthly():
    cal=xcals.get_calendar('XNYS',start='2022-01-20',end='2023-06-10')
    days=cal.sessions_in_range('2022-02-01','2023-05-31');idx=days[~days.to_period('M').duplicated(keep='last')]
    tax=pd.DataFrame({'A':np.arange(len(idx),dtype=float)},index=idx);assets=tax*0+1000
    ends=pd.DataFrame({'A':[f'{d.year-1}-12-31'for d in idx]},index=idx)
    return tax,assets,ends,idx[-2:]


def test_calendar_lags_and_fiscal_spacing_guard():
    t,a,e,d=monthly();x=calendar_tax_change_inputs(t,a,e,d)
    assert x['panel']['fund:quarter_tax_current'].iloc[0,0]-x['panel']['fund:quarter_tax_lag12m'].iloc[0,0]==12
    e.loc[d[0],'A']='2020-12-31';assert not calendar_tax_change_inputs(t,a,e,d)['quarter_year_spacing_clear'].iloc[0,0]
    with pytest.raises(ValueError):calendar_tax_change_inputs(t.drop(t.index[4]),a.drop(a.index[4]),e.drop(e.index[4]),d)


def test_formula_sign_zero_and_nonpositive_assets():
    frame=pd.DataFrame([[10.,0.,-10.,20.]],index=pd.to_datetime(['2024-03-28']),columns=list('ABCD'))
    fields={'fund:quarter_tax_current':frame,'fund:quarter_tax_lag12m':frame*0,'fund:annual_assets_lag12m':frame*0+1000}
    fields['fund:annual_assets_lag12m'].iloc[0,3]=0
    result=Registry().compute('core_quarterly_tax_change_assets',fields)
    np.testing.assert_allclose(result,[[.01,0.,-.01,np.nan]],equal_nan=True)


def test_three_calendar_month_labels_and_default_parity():
    cal=xcals.get_calendar('XNYS',start='2023-12-20',end='2024-12-10');idx=cal.sessions_in_range('2024-01-02','2024-09-30')
    p=pd.DataFrame({'A':np.arange(len(idx))+100.},index=idx);events=p*0==1;dates=pd.to_datetime(['2024-03-28','2024-06-28','2024-07-31'])
    a=calendar_month_price_returns(p,dates,event_mask=events,horizon_months=1);b=next_month_price_returns(p,dates,event_mask=events)
    pd.testing.assert_frame_equal(a['returns'],b['returns'],check_exact=True)
    q=calendar_month_price_returns(p,dates,event_mask=events,horizon_months=3)
    assert q['windows'][0]['end']=='2024-06-28'and q['windows'][1]['end']=='2024-09-30'
    assert not q['windows'][2]['mature']and pd.isna(q['returns'].iloc[2,0])
    events.loc['2024-04-15','A']=True
    assert pd.isna(calendar_month_price_returns(p,dates,event_mask=events,horizon_months=3)['returns'].iloc[0,0])
