from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.annual_rd_capital_inputs import index_annual_operating_filings,index_rd_capital_facts,rd_capital_snapshot,rd_capital_calendar_lags
from src.factors.registry import Registry
from src.factors.zoo.core.rd_capital_small_proxy import compute


def inputs():
    meta=[dict(form='10-K',accessionNumber='0000000001-23-000001',reportDate='2022-12-31',filingDate='2023-02-01',acceptanceDateTime='2023-02-01T12:00Z')]
    row=dict(form='10-K',accn=meta[0]['accessionNumber'],end='2022-12-31',filed='2023-02-01')
    facts={'facts':{'us-gaap':{'ResearchAndDevelopmentExpense':{'units':{'USD':[{**row,'start':'2022-01-01','val':10}]}},'Assets':{'units':{'USD':[{**row,'val':100}]}}}}}
    return meta,facts


def snapshot(meta,facts,asof='2023-03-31T20:00Z'):
    return rd_capital_snapshot(index_annual_operating_filings(meta),index_rd_capital_facts(facts),asof=asof)


def test_exact_current_annual_without_irrelevant_fields():
    meta,facts=inputs();actual=snapshot(meta,facts)
    assert actual['status']=='KNOWN_FIELDS'and actual['rd']=='10'and actual['assets']=='100'
    facts['facts']['us-gaap']['ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost']={'units':{'USD':[{'val':999}]}}
    assert snapshot(meta,facts)==actual


@pytest.mark.parametrize('change',[{'form':'10-Q'},{'accn':'old'},{'end':'2021-12-31'},{'start':'2022-10-01'},{'filed':'2023-02-02'},{'val':True},{'val':'bad'}])
def test_strict_rd_identity(change):
    meta,facts=inputs();facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0].update(change)
    assert snapshot(meta,facts)['rd']is None


def test_latest_missing_does_not_fill_zero_or_rescue_older():
    meta,facts=inputs();older=deepcopy(meta[0]);older.update(accessionNumber='0000000001-22-000001',reportDate='2021-12-31',filingDate='2022-02-01',acceptanceDateTime='2022-02-01T12:00Z');meta.insert(0,older)
    facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0]['accn']=older['accessionNumber']
    actual=snapshot(meta,facts);assert actual['accession']==meta[-1]['accessionNumber']and actual['rd']is None


@pytest.mark.parametrize('value',[0,-10])
def test_observed_signed_rd(value):
    meta,facts=inputs();facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0]['val']=value
    assert snapshot(meta,facts)['rd']==str(value)


def test_conflicts_wrong_units_and_stale_not_accepted():
    meta,facts=inputs();row=facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'][0]
    facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'].append({**row,'val':11})
    assert snapshot(meta,facts)['rd']is None
    meta,facts=inputs();node=facts['facts']['us-gaap']['Assets']['units'];node['EUR']=node.pop('USD')
    assert snapshot(meta,facts)['assets']is None
    assert snapshot(meta,facts,'2025-03-31T20:00Z')['status']=='UNKNOWN'


def test_availability_and_future_facts():
    meta,facts=inputs();assert snapshot(meta,facts,'2023-02-01T12:59Z')['rd']is None
    original=snapshot(meta,facts);rows=facts['facts']['us-gaap']['ResearchAndDevelopmentExpense']['units']['USD'];rows.append({**rows[0],'filed':'2024-02-01','val':999})
    assert snapshot(meta,facts)==original


def test_calendar_lags_do_not_compress_missing_months():
    dates=pd.to_datetime(['2019-03-29','2020-03-31','2021-03-31','2022-03-31','2023-03-31'])
    source=pd.DataFrame(dict(rd=[1,2,3,4,5],assets=100),index=dates)
    actual=rd_capital_calendar_lags(source,dates[-1:])
    assert actual.iloc[0].tolist()==[5,4,3,2,1,100]
    missing=rd_capital_calendar_lags(source.drop(dates[1]),dates[-1:])
    assert np.isnan(missing.iloc[0].rd_lag36m)and missing.iloc[0].rd_lag48m==1


def panel():
    f=pd.DataFrame([range(1,10)],index=pd.to_datetime(['2023-03-31']),columns=list('ABCDEFGHI'),dtype=float)
    result={'fund:rdcap_rd'+('_lag'+str(lag)+'m'if lag else ''):f*0+i for i,lag in enumerate([0,12,24,36,48],1)}
    result['fund:rdcap_assets']=f*0+100;result['fund:rdcap_market_proxy']=f
    return result


def test_weights_size_universe_before_rd_mask_and_scale_invariance():
    values=panel();raw=Registry().compute('core_rd_capital_small_proxy',values)
    assert raw.iloc[0,:3].tolist()==pytest.approx([.07]*3)
    assert raw.iloc[0,3:].isna().all()
    changed={k:v.copy()for k,v in values.items()};changed['fund:rdcap_rd'].iloc[0,0]=np.nan
    actual=compute(changed);assert actual.iloc[0,1:3].notna().all()and actual.iloc[0,3:].isna().all()
    changed={k:(v*100 if 'market_proxy'in k else v)for k,v in values.items()}
    pd.testing.assert_frame_equal(raw,compute(changed),check_exact=True)


def test_missing_lag_is_unknown_and_tied_sizes_do_not_invent_groups():
    values=panel();values['fund:rdcap_rd_lag48m'].iloc[0,0]=np.nan
    assert np.isnan(compute(values).iloc[0,0])
    values['fund:rdcap_market_proxy']*=0;values['fund:rdcap_market_proxy']+=1
    assert compute(values).isna().all().all()
