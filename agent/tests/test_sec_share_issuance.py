import copy

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.sec_share_issuance import (
    index_dei_share_facts, select_reported_dei_shares, share_issuance_endpoints,
)
from src.factors.registry import Registry


def source(value=100):
    filing=dict(form='10-K',reportDate='2022-12-31',accessionNumber='old',
        acceptanceDateTime='2023-02-01T21:00:00Z',filingDate='2023-02-01')
    fact=dict(accn='old',end='2023-01-20',filed='2023-02-01',form='10-K',val=value)
    cf=dict(facts={'dei':{'EntityCommonStockSharesOutstanding':{'units':{'shares':[fact]}}}})
    return filing,cf


def test_original_source_identity_and_acceptance_delay():
    filing,cf=source();index=index_dei_share_facts(cf)
    assert select_reported_dei_shares([filing],index,asof='2023-02-01T21:59:59Z')['status']=='UNKNOWN'
    r=select_reported_dei_shares([filing],index,asof='2023-02-01T22:00:00Z')
    assert r['value']=='100' and r['observation_date']=='2023-01-20'


def test_new_missing_filing_invalidates_older_shares():
    filing,cf=source();later=dict(filing,reportDate='2023-03-31',accessionNumber='new',
        acceptanceDateTime='2023-05-01T20:00:00Z',filingDate='2023-05-01')
    r=select_reported_dei_shares([filing,later],index_dei_share_facts(cf),asof='2023-05-01T22:00:00Z')
    assert r['accession']=='new' and r['status']=='UNKNOWN'


@pytest.mark.parametrize('change',[{'val':0},{'val':-1},{'val':1.5},{'val':'NaN'},
    {'filed':'2023-02-02'},{'form':'10-Q'},{'end':'2022-12-20'}])
def test_bad_fact_cannot_become_zero_or_a_positive_observation(change):
    filing,cf=source();cf['facts']['dei']['EntityCommonStockSharesOutstanding']['units']['shares'][0].update(change)
    assert select_reported_dei_shares([filing],index_dei_share_facts(cf),asof='2023-03-31T20:05:00Z')['status']=='UNKNOWN'


def test_conflict_and_freshness_and_clock_contract():
    filing,cf=source();rows=cf['facts']['dei']['EntityCommonStockSharesOutstanding']['units']['shares'];rows.append(dict(rows[0],val=101))
    assert select_reported_dei_shares([filing],index_dei_share_facts(cf),asof='2023-03-31T20:05:00Z')['status']=='UNKNOWN'
    filing,cf=source()
    assert select_reported_dei_shares([filing],index_dei_share_facts(cf),asof='2023-09-29T20:05:00Z')['status']=='UNKNOWN'
    with pytest.raises(ValueError):
        select_reported_dei_shares([filing],index_dei_share_facts(cf),asof='2023-03-31')


def test_wrong_unit_and_weighted_average_are_not_dei_point_shares():
    filing,cf=source();tag=cf['facts']['dei']['EntityCommonStockSharesOutstanding'];tag['units']['USD']=tag['units'].pop('shares')
    assert select_reported_dei_shares([filing],index_dei_share_facts(cf),asof='2023-03-31T20:05:00Z')['status']=='UNKNOWN'
    assert select_reported_dei_shares([filing],{},asof='2023-03-31T20:05:00Z')['status']=='UNKNOWN'


def snapshots():
    cal=xcals.get_calendar('XNYS');sessions=cal.sessions_in_range('2020-01-01','2022-12-31').tz_localize(None)
    months=pd.DatetimeIndex(pd.Series(sessions,index=sessions).groupby(sessions.to_period('M')).last())
    records={}
    for i,day in enumerate(months):
        label=str(day.date());records[label]=dict(status='AVAILABLE_REPORTED_SHARES',value=str(100+i),
            available_at=(cal.session_close(day)-pd.Timedelta(days=1)).isoformat(),unit='shares',
            tag='dei:EntityCommonStockSharesOutstanding',observation_date=label,report_date=label,
            filed_date=label,accession='source'+str(i))
    return months,{'A.US':records}


def test_exact_six_and_eighteen_calendar_lags_with_missing_intermediate_month():
    months,records=snapshots();records['A.US'][str(months[20].date())]={'status':'UNKNOWN'}
    out=share_issuance_endpoints(records,{},months=months,symbols=['A.US'])
    assert out['older'].iloc[-1,0]==117 and out['newer'].iloc[-1,0]==129
    assert out['older'].iloc[:18].isna().all().all()
    r=Registry().compute('core_neg_share_issuance_1y',{'fund:share_issue_older':out['older'],'fund:share_issue_newer':out['newer']})
    assert r.iloc[-1,0]==pytest.approx(-(129/117-1))


def test_crossing_unit_event_unknown_and_future_event_not_used():
    months,records=snapshots();last=str(months[-1].date())
    plain=share_issuance_endpoints(records,{},months=months,symbols=['A.US'])
    event=dict(session=str(months[22].date()),kind='INTEGER_FORWARD_SPLIT_MODEL',ratio='2')
    blocked=share_issuance_endpoints(records,{'A.US':[event]},months=months,symbols=['A.US'])
    assert pd.isna(blocked['older'].iloc[-1,0])
    future=share_issuance_endpoints(records,{'A.US':[dict(event,session='2024-01-02')]},months=months,symbols=['A.US'])
    pd.testing.assert_frame_equal(plain['older'],future['older'],check_exact=True)


def test_missing_endpoint_and_noncalendar_grid_rejected_or_unknown():
    months,records=snapshots();del records['A.US'][str(months[-7].date())]
    out=share_issuance_endpoints(records,{},months=months,symbols=['A.US']);assert pd.isna(out['newer'].iloc[-1,0])
    with pytest.raises(ValueError,match='Consecutive'):
        share_issuance_endpoints(records,{},months=months.delete(10),symbols=['A.US'])
    bad=months.copy().to_list();bad[-1]=bad[-1]-pd.Timedelta(days=1)
    with pytest.raises(ValueError,match='month-end'):
        share_issuance_endpoints(records,{},months=bad,symbols=['A.US'])


def test_source_after_endpoint_close_is_rejected_even_on_same_date():
    months,records=snapshots();day=months[-7];cal=xcals.get_calendar('XNYS')
    records['A.US'][str(day.date())]['available_at']=(cal.session_close(day)+pd.Timedelta(minutes=6)).isoformat()
    with pytest.raises(ValueError,match='endpoint contract'):
        share_issuance_endpoints(records,{},months=months,symbols=['A.US'])


def test_future_snapshot_and_source_truncation_preserve_native_history():
    months,records=snapshots();cut=months[25]
    full=share_issuance_endpoints(records,{},months=months,symbols=['A.US'])
    changed=copy.deepcopy(records)
    for day,r in changed['A.US'].items():
        if pd.Timestamp(day)>cut:r['value']='999999'
    future=share_issuance_endpoints(changed,{},months=months,symbols=['A.US'])
    prefix=share_issuance_endpoints({s:{d:r for d,r in v.items() if pd.Timestamp(d)<=cut}for s,v in records.items()}, {},months=months[months<=cut],symbols=['A.US'])
    pd.testing.assert_frame_equal(full['newer'].loc[:cut],future['newer'].loc[:cut],check_exact=True)
    pd.testing.assert_frame_equal(full['newer'].loc[:cut],prefix['newer'],check_exact=True)
