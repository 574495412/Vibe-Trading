import hashlib
import pandas as pd
import pytest
from backtest.loaders.repurchase_calendar import repurchase_notice_calendar
from src.quantlib.repurchase_calendar import RepurchaseCalendarPolicy,notice_deadline


def fixture():
    text='The Board authorized an additional repurchase of common stock.'
    body=('<html><h1>ACME</h1><p>'+text+'</p></html>').encode();digest=hashlib.sha256(body).hexdigest()
    d=pd.DataFrame([dict(event_id='c1__a1__ACME.US',version_id='v1',symbol='ACME.US',issuer_id='cik:1',published_at='2024-03-08T19:00:00Z',available_at='2024-03-08T20:00:00Z',source_url='https://example.org/a',content_sha256=digest)])
    r=pd.DataFrame([dict(link_id='L1',event_id=d.event_id.iloc[0],version_id='v1',symbol='ACME.US',issuer_id='cik:1',known_at='2026-11-14T16:00:00Z',relation='direct_business_subject',identity_evidence='ACME',relation_evidence=text,review_method='technicalfixture')])
    t=pd.DataFrame([dict(link_id='L1',terms_known_at='2026-11-14T16:00:00Z',authorization_state='current_authorization_disclosure',program_change='additional',instrument_scope='common_equity',authorization_date=None,authorization_date_text=None,effective_date=None,effective_date_text=None,terms_evidence=text,completion_status='not_certified')])
    s=[dict(source_id='c1__a1',symbols=['ACME.US'],published_at=d.published_at.iloc[0],available_at=d.available_at.iloc[0],status='primary_source_ready_for_semantic_review')]
    days=pd.DatetimeIndex(['2024-03-08','2024-03-11','2024-03-12'])
    return d,r,t,{digest:body},s,days


def test_actual_review_clock_never_backdates_and_unknown_remains_separate():
    actual=repurchase_notice_calendar(*fixture())
    assert actual['notices']=={}and actual['uncertainty']['2024-03-08'][0]['symbol']=='ACME.US'
    assert not actual['complete_news_coverage']


def test_explicit_counterfactual_maps_source_to_completed_close_without_mutation():
    values=fixture();before=values[1].copy(deep=True)
    result=repurchase_notice_calendar(*values,counterfactual_review_clock=True)
    assert len(result['notices']['2024-03-08'])==1 and not result['uncertainty']
    pd.testing.assert_frame_equal(values[1],before)


def test_after_close_event_maps_next_actual_session_and_real_future_truncation():
    values=list(fixture());values[0]['published_at']='2024-03-08T21:01:00Z';values[0]['available_at']='2024-03-08T22:01:00Z';values[4][0].update(published_at='2024-03-08T21:01:00Z',available_at='2024-03-08T22:01:00Z')
    result=repurchase_notice_calendar(*values,counterfactual_review_clock=True)
    assert '2024-03-08'not in result['notices']and len(result['notices']['2024-03-11'])==1
    values[5]=values[5][:1]
    short=repurchase_notice_calendar(*values,counterfactual_review_clock=True)
    assert short['notices']=={}and short['uncertainty']=={}


def test_unknown_and_unreviewed_ready_sources_are_not_zero_news():
    v=list(fixture());v[4]+=[dict(source_id='c1__a2',symbols=['OTHER.US'],published_at='2024-03-08T15:00:00Z',available_at='2024-03-08T16:00:00Z',status='unknown'),dict(source_id='c1__a3',symbols=['THIRD.US'],published_at='2024-03-08T15:00:00Z',available_at='2024-03-08T16:00:00Z',status='primary_source_ready_for_semantic_review')]
    out=repurchase_notice_calendar(*v,counterfactual_review_clock=True)
    assert {r['symbol']for r in out['uncertainty']['2024-03-08']}=={'OTHER.US','THIRD.US'}


def test_historical_arrangement_is_not_certified_transaction_or_fresh_notice():
    v=list(fixture());v[2]['authorization_state']='historical_authorization_execution';v[2]['program_change']='not_current'
    out=repurchase_notice_calendar(*v,counterfactual_review_clock=True)
    assert not out['notices']and not out['uncertainty']and not out['actual_transactions_certified']


def test_original_version_contract_rejects_later_version_instead_of_rewriting_past():
    v=list(fixture());extra=v[0].copy();extra['version_id']='v2';extra['available_at']='2024-03-11T15:00:00Z';v[0]=pd.concat([v[0],extra],ignore_index=True)
    with pytest.raises(ValueError,match='One original'):repurchase_notice_calendar(*v,counterfactual_review_clock=True)


@pytest.mark.parametrize('when,deadline',[
    ('2024-03-08T21:00:00Z','2024-03-11T20:00:00Z'),
    ('2024-11-01T20:00:00Z','2024-11-04T21:00:00Z'),
    ('2024-11-29T18:00:00Z','2024-12-02T18:00:00Z'),
])
def test_three_local_calendar_days_handles_dst_and_early_close(when,deadline):
    assert notice_deadline(when)==pd.Timestamp(deadline)


def context():
    return dict(counterfactual_review_clock=True,decision_closes={'2024-03-08':'2024-03-08T21:00:00Z','2024-03-11':'2024-03-11T20:00:00Z'},notices={'2024-03-08':[dict(symbol='ACME.US',notification_id='N1',available_at='2024-03-08T20:00:00Z')]},uncertainty={})


def position():
    return dict(size=3,campaign=dict(id='old',metadata=dict(notice_observed_at='2024-03-08T21:00:00Z')))


def test_next_session_intent_not_fill_and_native_budget_only_declared():
    policy=RepurchaseCalendarPolicy(context());state=dict(available_cash=100,positions={},bootstrap=False)
    out=policy.plan({'ACME.US':dict(close=30.,volume=10.)},state,pd.Timestamp('2024-03-08'))
    assert len(out)==1 and out[0]['kind']=='buy_open'and out[0]['quantity']==3 and out[0]['cash_budget']==100
    assert out[0]['metadata']['deadline_at']=='2024-03-11T20:00:00+00:00'and state['positions']=={}


def test_expiry_queues_full_campaign_exit_at_first_eligible_close():
    out=RepurchaseCalendarPolicy(context()).plan({},dict(available_cash=0,positions={'ACME.US':position()}),pd.Timestamp('2024-03-11'))
    assert out==[dict(id='notice-exit:2024-03-11:ACME.US',kind='sell_open',symbol='ACME.US',quantity=3,campaign_id='old')]


def test_new_notification_refreshes_before_exit_and_does_not_scale_position():
    c=context();c['notices']['2024-03-11']=[dict(symbol='ACME.US',notification_id='N2',available_at='2024-03-11T19:00:00Z')]
    assert RepurchaseCalendarPolicy(c).plan({},dict(available_cash=100,positions={'ACME.US':position()}),pd.Timestamp('2024-03-11'))==[]


def test_uncertain_source_while_held_fails_unknown_before_refresh_or_exit():
    c=context();c['uncertainty']['2024-03-11']=[dict(symbol='ACME.US')]
    with pytest.raises(ValueError,match='UNKNOWN_REPURCHASE_SOURCE_DURING_HOLD'):
        RepurchaseCalendarPolicy(c).plan({},dict(available_cash=0,positions={'ACME.US':position()}),pd.Timestamp('2024-03-11'))


def test_uncertain_fresh_entry_is_blocked_without_zero_fill_or_later_retry():
    c=context();c['uncertainty']['2024-03-08']=[dict(symbol='ACME.US')];policy=RepurchaseCalendarPolicy(c)
    assert policy.plan({'ACME.US':dict(close=30.,volume=10.)},dict(available_cash=100,positions={}),pd.Timestamp('2024-03-08'))==[]
    assert policy.plan({'ACME.US':dict(close=30.,volume=10.)},dict(available_cash=100,positions={}),pd.Timestamp('2024-03-11'))==[]


def test_missing_source_clock_stays_unplaced_instead_of_using_filing_date():
    v=list(fixture());v[4].append(dict(source_id='c1__unknown',symbols=['ACME.US'],published_at=None,available_at=None,filing_date='2024-03-08',status='unknown'))
    result=repurchase_notice_calendar(*v,counterfactual_review_clock=True)
    assert len(result['unplaced_uncertainty'])==1
    assert result['unplaced_uncertainty'][0]['published_at']is None
    assert result['unplaced_uncertainty'][0]['available_at']is None
    assert result['unplaced_uncertainty'][0]['reported_filing_date']=='2024-03-08'


def test_unplaced_chronology_fails_unknown_without_selective_historical_entry_filter():
    c=context();c['unplaced_uncertainty']=[dict(source_id='later-with-unknown-clock')]
    with pytest.raises(ValueError,match='UNKNOWN_REPURCHASE_SOURCE_CLOCK'):
        RepurchaseCalendarPolicy(c)
