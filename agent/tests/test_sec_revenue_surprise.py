from copy import deepcopy
from statistics import mean,stdev
import math

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.sec_quarterly_revenue import quarterly_revenue_records,select_revenue_snapshot
from src.quantlib.revenue_surprise import monthly_revenue_surprise
from src.factors.registry import Registry


def filing(accession='one',form='10-Q',end='2023-03-31',accepted='2023-05-01T20:00:00Z',filed='2023-05-01'):
    return dict(accessionNumber=accession,form=form,reportDate=end,acceptanceDateTime=accepted,filingDate=filed)


def fact(value,**change):
    row=dict(accn='one',start='2023-01-01',end='2023-03-31',val=value,form='10-Q',filed='2023-05-01');row.update(change);return row


def data(revenue=None,shares=None):
    return dict(Revenues=dict(units={'USD':[fact(1000)] if revenue is None else revenue}),WeightedAverageNumberOfSharesOutstandingBasic=dict(units={'shares':[fact(100)] if shares is None else shares}))


def test_same_quarter_accession_ratio_and_exact_availability():
    rows=quarterly_revenue_records([filing()],data())
    assert rows[0]['value']=='10'
    assert rows[0]['available_at']=='2023-05-01T21:00:00+00:00'
    assert select_revenue_snapshot(rows,'2023-05-01T20:59:59Z')['value'] is None
    assert select_revenue_snapshot(rows,'2023-05-01T21:00:00Z')['value']=='10'


@pytest.mark.parametrize('bad',['missing','zero','negative','nan','other_accession','start','annual','filed','form'])
def test_missing_or_incompatible_denominator_is_unknown(bad):
    shares=[fact(100)]
    if bad=='missing':shares=[]
    elif bad in {'zero','negative','nan'}:shares[0]['val']={'zero':0,'negative':-1,'nan':'NaN'}[bad]
    elif bad=='other_accession':shares[0]['accn']='other'
    elif bad=='start':shares[0]['start']='2023-01-02'
    elif bad=='annual':shares[0]['start']='2022-04-01'
    elif bad=='filed':shares[0]['filed']='2023-06-01'
    else:shares[0]['form']='10-K'
    row=quarterly_revenue_records([filing()],data(shares=shares))[0]
    assert row['value'] is None and row['status']=='UNKNOWN'


def test_equal_alias_duplicates_collapse_but_different_revenue_is_conflict():
    gaap=data();gaap['SalesRevenueNet']=dict(units={'USD':[fact(1000)]})
    assert quarterly_revenue_records([filing()],gaap)[0]['value']=='10'
    gaap['SalesRevenueNet']['units']['USD'][0]['val']=900
    assert quarterly_revenue_records([filing()],gaap)[0]['value'] is None


def test_quarter_unknown_invalidates_prior_but_absent_direct_q4_does_not_fabricate():
    m=[filing(),filing('two',end='2023-06-30',accepted='2023-08-01T20:00:00Z',filed='2023-08-01')]
    records=quarterly_revenue_records(m,data())
    assert select_revenue_snapshot(records,'2023-08-02T20:00Z')['status']=='UNKNOWN'
    # Annual without any direct75-105day fact is absent as a directQ4 report.
    records=quarterly_revenue_records([filing(),filing('two',form='10-K',end='2023-06-30',accepted='2023-08-01T20:00:00Z',filed='2023-08-01')],data())
    assert len(records)==1 and select_revenue_snapshot(records,'2023-08-02T20:00Z')['value']=='10'
    assert select_revenue_snapshot(records,'2023-10-02T20:00Z')['status']=='STALE'


def test_amendment_is_known_only_after_own_clock_and_future_records_do_not_rewrite_past():
    gaap=data();gaap['Revenues']['units']['USD'].append(fact(1100,accn='two',filed='2023-06-01',form='10-Q/A'))
    gaap['WeightedAverageNumberOfSharesOutstandingBasic']['units']['shares'].append(fact(100,accn='two',filed='2023-06-01',form='10-Q/A'))
    metadata=[filing(),filing('two',form='10-Q/A',accepted='2023-06-01T20:00:00Z',filed='2023-06-01')]
    records=quarterly_revenue_records(metadata,gaap)
    assert select_revenue_snapshot(records,'2023-05-31T20:00Z')['value']=='10'
    assert select_revenue_snapshot(records,'2023-06-01T21:00Z')['value']=='11'
    assert select_revenue_snapshot(records[:1],'2023-05-31T20:00Z')==select_revenue_snapshot(records,'2023-05-31T20:00Z')


def test_naive_acceptance_or_asof_rejects():
    with pytest.raises(ValueError,match='timezone'):quarterly_revenue_records([filing(accepted='2023-05-01T20:00:00')],data())
    with pytest.raises(ValueError,match='clock'):select_revenue_snapshot([],'2023-05-01')


def scalar(values,i):
    def growth(j):return values[j]-values[j-12] if j>=12 and math.isfinite(values[j]) and math.isfinite(values[j-12]) else None
    def innovation(j):
        g=growth(j)
        if g is None:return None
        past=[growth(j-3*k) for k in range(1,9) if j-3*k>=0];past=[v for v in past if v is not None]
        return g-mean(past) if past else None
    current=innovation(i);past=[innovation(i-3*k) for k in range(1,9) if i-3*k>=0];past=[v for v in past if v is not None]
    sd=stdev(past) if len(past)>1 else None
    return current/sd if current is not None and sd is not None and sd>1e-8 else None


def series():
    dates=pd.date_range('2010-01-31',periods=120,freq='ME');rng=np.random.default_rng(813)
    return pd.DataFrame({'A':10+np.cumsum(rng.normal(size=len(dates)))},index=dates)


def test_source_all_lag_stages_and_missing_skip_match_scalar():
    raw=series();raw.iloc[32,0]=np.nan
    result=monthly_revenue_surprise(raw)
    for i in range(len(raw)):
        expected=scalar(raw.A.tolist(),i)
        assert np.isnan(result.iloc[i,0]) if expected is None else result.iloc[i,0]==pytest.approx(expected,rel=1e-10,abs=1e-10)
    native=Registry().compute('core_sec_drift_revenue_surprise',{'fund:quarter_revenue_per_basic_share':raw})
    pd.testing.assert_frame_equal(result,native,check_exact=True)


def test_future_values_and_history_truncation_do_not_change_prefix():
    raw=series();result=monthly_revenue_surprise(raw);changed=raw.copy();changed.iloc[81:]*=-19
    pd.testing.assert_frame_equal(result.iloc[:81],monthly_revenue_surprise(changed).iloc[:81],check_exact=True)
    pd.testing.assert_frame_equal(result.iloc[:81],monthly_revenue_surprise(raw.iloc[:81]),check_exact=True)


def test_missing_month_is_not_compressed_and_flat_history_is_unknown():
    raw=series()
    with pytest.raises(ValueError,match='consecutive'):monthly_revenue_surprise(raw.drop(raw.index[30]))
    assert monthly_revenue_surprise(raw*0+10).isna().all().all()
