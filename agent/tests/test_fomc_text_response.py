import hashlib
import math

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pytest

from backtest.loaders.fomc_text import statement_text,expanding_statement_novelty,admitted_statement_windows
from src.quantlib.event_response_history import completed_response_moments
from src.factors.registry import Registry


def html(tail='Voting for the monetary policy action were One and Two.'):
    return (f'<span class="article__time">March 22, 2023</span><p>For release at 2:00 p.m. EDT</p>'
            f'<div class="col-xs-12 col-sm-8 col-md-8"><p>Recent growth remains positive.</p>'
            f'<p>The target range for the federal funds rate will increase.</p><p>{tail}</p>'
            '<p>Implementation and discount rate boilerplate.</p></div>').encode()


def test_original_main_text_excludes_votes_and_later_boilerplate():
    body=html();result=statement_text(body,source_sha256=hashlib.sha256(body).hexdigest(),published_at='2023-03-22T14:00:00-04:00')
    assert result['paragraphs']==2
    assert 'Voting' not in result['text'] and 'discount' not in result['text']
    changed=html('Voting for the monetary policy action were Different Names.')
    other=statement_text(changed,source_sha256=hashlib.sha256(changed).hexdigest(),published_at='2023-03-22T14:00:00-04:00')
    assert result['text_sha256']==other['text_sha256']


@pytest.mark.parametrize('votes',['12 – 0','11-1'])
def test_source_intro_vote_format_excludes_vote_without_dropping_event(votes):
    body=html('For media inquiries, contact press office.').replace(
        b'<p>Recent growth',f'<p>The Federal Open Market Committee approved the following statement for release by a {votes} vote:</p><p>Recent growth'.encode())
    result=statement_text(body,source_sha256=hashlib.sha256(body).hexdigest(),published_at='2023-03-22T14:00:00-04:00')
    assert result['paragraphs']==2 and 'vote' not in result['text'] and 'media' not in result['text']


@pytest.mark.parametrize('change',['hash','clock','date','voting'])
def test_wrong_original_source_or_boundary_rejects(change):
    body=html();clock='2023-03-22T14:00:00-04:00';digest=hashlib.sha256(body).hexdigest()
    if change=='hash':digest='a'*64
    elif change=='clock':clock='2023-03-22T15:00:00-04:00'
    elif change=='date':clock='2023-03-23T14:00:00-04:00'
    else:body=html('Unrelated ending');digest=hashlib.sha256(body).hexdigest()
    with pytest.raises(ValueError):statement_text(body,source_sha256=digest,published_at=clock)


def docs(texts=None):
    if texts is None:texts=['alpha alpha common','beta common','alpha beta common']
    return pd.DataFrame(dict(event_id=[str(i) for i in range(len(texts))],available_at=pd.date_range('2023-01-01',periods=len(texts),freq='MS',tz='UTC'),text=texts))


def test_prefix_idf_and_cosine_match_scalar_math():
    result=expanding_statement_novelty(docs())
    assert math.isnan(result.novelty.iloc[0])
    assert result.novelty.iloc[1]==1
    assert result.novelty.iloc[2]==pytest.approx(1-1/math.sqrt(2))
    assert list(result.prefix_documents)==[1,2,3]


def test_future_text_or_truncation_cannot_refit_past_idf():
    data=docs();base=expanding_statement_novelty(data)
    data.loc[2,'text']='many new unprecedented alphabetic terms'
    changed=expanding_statement_novelty(data);short=expanding_statement_novelty(data.iloc[:2])
    pd.testing.assert_frame_equal(base.iloc[:2],changed.iloc[:2],check_exact=True)
    pd.testing.assert_frame_equal(base.iloc[:2],short,check_exact=True)


def test_zero_idf_norm_remains_unknown_instead_of_zero_novelty():
    result=expanding_statement_novelty(docs(['same words','same words']))
    assert result.novelty.isna().all() and result.raw_cosine.iloc[1]==1


def test_duplicate_or_unordered_document_clocks_reject():
    data=docs();data.loc[1,'available_at']=data.available_at.iloc[0]
    with pytest.raises(ValueError):expanding_statement_novelty(data)
    data=docs();data.loc[1,'event_id']='0'
    with pytest.raises(ValueError):expanding_statement_novelty(data)


def windows():
    return [dict(event_id='one',available_at='2024-01-02T20:00Z',completion_at='2024-01-08T21:00Z',sessions=['2024-01-02','2024-01-03','2024-01-04','2024-01-05','2024-01-08'],novelty=.2),
            dict(event_id='two',available_at='2024-01-10T20:00Z',completion_at='2024-01-17T21:00Z',sessions=['2024-01-10','2024-01-11','2024-01-12','2024-01-16','2024-01-17'],novelty=.6)]


def responses():return pd.DataFrame({'A':[.1,.3],'B':[np.nan,.2]},index=pd.DatetimeIndex(['2024-01-08','2024-01-17']))


def decisions():
    index=pd.DatetimeIndex(['2024-01-12','2024-01-19'])
    return pd.Series(pd.DatetimeIndex(['2024-01-12T21:00Z','2024-01-19T21:00Z']),index=index)


def test_only_completed_history_and_same_stock_event_denominators():
    result=completed_response_moments(responses(),windows(),decisions())['panel']
    panel=dict(close=result['weighted_sum']*0+100,event_weighted_response_sum=result['weighted_sum'],event_weight_sum=result['weight_sum'],event_complete_windows=result['complete_windows'])
    value=Registry().compute('core_weighted_completed_response',panel)
    assert np.isnan(value.iloc[0,0]) and np.isnan(value.iloc[1,1])
    assert value.iloc[1,0]==pytest.approx((.1*.2+.3*.6)/.8)
    assert result['complete_windows'].iloc[1,1]==1
    assert result['weight_sum'].iloc[1,1]==.6


def test_future_window_does_not_change_earlier_moments_and_expiry_is_explicit():
    base=completed_response_moments(responses(),windows(),decisions())
    changed=responses();changed.iloc[1]*=99
    short=completed_response_moments(changed,windows(),decisions().iloc[:1])
    for k,f in base['panel'].items():pd.testing.assert_frame_equal(f.iloc[:1],short['panel'][k],check_exact=True)
    late=pd.Series(pd.DatetimeIndex(['2025-01-20T21:00Z']),index=pd.DatetimeIndex(['2025-01-20']))
    result=completed_response_moments(responses(),windows(),late)['panel']
    assert result['complete_windows'].eq(0).all().all()


def test_zero_weight_denominator_is_unknown_and_invalid_window_rejects():
    value=responses();w=windows()
    for row in w:row['novelty']=0.
    moments=completed_response_moments(value,w,decisions())['panel']
    panel=dict(close=moments['weighted_sum']*0+100,event_weighted_response_sum=moments['weighted_sum'],event_weight_sum=moments['weight_sum'],event_complete_windows=moments['complete_windows'])
    from src.factors.zoo.core.weighted_completed_response import compute
    from src.factors.registry import RegistryError
    assert compute(panel).isna().all().all()
    with pytest.raises(RegistryError):Registry().compute('core_weighted_completed_response',panel)
    w[0]['novelty']=-.1
    with pytest.raises(ValueError):completed_response_moments(value,w,decisions())


def test_native_window_admission_after_release_with_holiday_and_future_close():
    cal=xcals.get_calendar('XNYS');sessions=cal.sessions_in_range('2024-07-01','2024-07-12');closes=cal.schedule.close.reindex(sessions)
    events=pd.DataFrame([dict(event_id='f',published_at='2024-07-03T14:00:00-04:00',available_at='2024-07-03T15:00:00-04:00',novelty=.5,source_url='https://example.org',content_sha256='a'*64)])
    result=admitted_statement_windows(events,closes,closes,reaction_closes=5)
    assert result['windows'][0]['sessions']==['2024-07-05','2024-07-08','2024-07-09','2024-07-10','2024-07-11']
    assert pd.Timestamp(result['windows'][0]['completion_at'])==pd.Timestamp('2024-07-11T20:00Z')
