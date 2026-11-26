import numpy as np
import pandas as pd
import pytest
import exchange_calendars as xcals
from backtest.loaders.macro_response_windows import admitted_macro_response_windows,prepared_response_endpoints
from src.factors.registry import Registry

def sessions():return xcals.get_calendar('XNYS').sessions_in_range('2024-01-02','2024-08-30')

def events(*rows):
    values=[]
    for row in rows:
        value=dict(event_id='one',event_type='CPI',published_at='2024-07-03T08:30:00-04:00',available_at='2024-07-03T09:30:00-04:00',source_url='https://example.org/release',content_sha256='a'*64);value.update(row);values.append(value)
    return pd.DataFrame(values)

def test_five_closes_after_availability_and_pending_event_fallback():
    frame=events({},dict(event_id='new',event_type='FOMC',published_at='2024-07-03T14:00:00-04:00',available_at='2024-07-03T15:00:00-04:00'))
    result=admitted_macro_response_windows(frame,sessions(),pd.DatetimeIndex(['2024-07-10','2024-07-11']))['chosen']
    assert result[0]['source_event_ids']==['one'] and result[0]['sessions']==['2024-07-03','2024-07-05','2024-07-08','2024-07-09','2024-07-10']
    assert result[1]['source_event_ids']==['new'] and result[1]['sessions'][0]=='2024-07-05'
    assert pd.Timestamp(result[0]['completion_at'])<=pd.Timestamp(result[0]['decision_close'])

def test_same_window_sources_merged_not_repeated():
    frame=events(dict(published_at='2024-06-12T08:30:00-04:00',available_at='2024-06-12T09:30:00-04:00'),dict(event_id='F',event_type='FOMC',published_at='2024-06-12T14:00:00-04:00',available_at='2024-06-12T15:00:00-04:00'))
    result=admitted_macro_response_windows(frame,sessions(),pd.DatetimeIndex(['2024-06-28']))
    assert result['raw_event_windows']==2 and result['distinct_completed_windows']==1 and result['merged_same_window_events']==1
    assert len(result['chosen'])==1 and result['chosen'][0]['source_event_ids']==['F','one']

def test_future_publication_cannot_change_prior_selected_window():
    prior=events({});later=events(dict(event_id='future',published_at='2024-07-15T08:30:00-04:00',available_at='2024-07-15T09:30:00-04:00'))
    dates=pd.DatetimeIndex(['2024-07-10'])
    assert admitted_macro_response_windows(prior,sessions(),dates)['chosen']==admitted_macro_response_windows(pd.concat([prior,later]),sessions(),dates)['chosen']

def test_expiry_does_not_carry_old_event_indefinitely():
    frame=events(dict(published_at='2024-01-02T08:30:00-05:00',available_at='2024-01-02T09:30:00-05:00'))
    result=admitted_macro_response_windows(frame,sessions(),pd.DatetimeIndex(['2024-01-31','2024-02-02']))
    assert [r['decision'] for r in result['chosen']]==['2024-01-31']

def test_missing_exchange_session_naive_clock_and_duplicate_id_reject():
    dates=pd.DatetimeIndex(['2024-07-10'])
    with pytest.raises(ValueError,match='Complete XNYS'):admitted_macro_response_windows(events({}),sessions().delete(10),dates)
    with pytest.raises(ValueError,match='timezone'):admitted_macro_response_windows(events(dict(available_at='2024-07-03T09:30')),sessions(),dates)
    with pytest.raises(ValueError,match='Unique'):admitted_macro_response_windows(events({},{}),sessions(),dates)

def prices():
    index=sessions();t=np.arange(len(index));return pd.DataFrame(dict(A=100*np.exp(t*.01),B=100*np.exp(t*.003)),index=index),pd.Series(100*np.exp(t*.002),index=index)

def window():return dict(decision='2024-07-10',sessions=['2024-07-03','2024-07-05','2024-07-08','2024-07-09','2024-07-10'])

def test_endpoint_statistic_matches_scalar_relative_return():
    close,market=prices();date=pd.DatetimeIndex(['2024-07-10']);result=prepared_response_endpoints(close,market,date,[window()])
    raw=Registry().compute('core_completed_window_excess_return',result['panel'])
    assert raw.iloc[0,0]==pytest.approx(np.exp(.04)-np.exp(.008))
    assert result['coverage'][0]['sessions']==5

@pytest.mark.parametrize('bad',['missing_stock','missing_market','nonpositive','event'])
def test_entire_response_window_required(bad):
    close,market=prices();mask=pd.DataFrame(False,index=close.index,columns=close.columns)
    if bad=='missing_stock':close.loc['2024-07-08','A']=np.nan
    elif bad=='missing_market':market.loc['2024-07-08']=np.nan
    elif bad=='nonpositive':close.loc['2024-07-08','A']=0
    else:mask.loc['2024-07-08','A']=True
    result=prepared_response_endpoints(close,market,pd.DatetimeIndex(['2024-07-10']),[window()],event_mask=mask)['panel']['close']
    assert np.isnan(result.iloc[0,0])
    assert np.isnan(result.iloc[0,1]) if bad=='missing_market' else pd.notna(result.iloc[0,1])

def test_future_prices_do_not_change_completed_endpoints():
    close,market=prices();dates=pd.DatetimeIndex(['2024-07-10']);base=prepared_response_endpoints(close,market,dates,[window()])['panel']
    close.loc[close.index>'2024-07-10']*=11;market.loc[market.index>'2024-07-10']*=13
    altered=prepared_response_endpoints(close,market,dates,[window()])['panel']
    for key in base:pd.testing.assert_frame_equal(base[key],altered[key],check_exact=True)

def test_future_or_compressed_price_window_rejected():
    close,market=prices();dates=pd.DatetimeIndex(['2024-07-10'])
    with pytest.raises(ValueError,match='completed'):prepared_response_endpoints(close,market,dates,[dict(decision='2024-07-10',sessions=['2024-07-05','2024-07-11'])])
    with pytest.raises(ValueError,match='Consecutive'):prepared_response_endpoints(close,market,dates,[dict(decision='2024-07-10',sessions=['2024-07-03','2024-07-10'])])
