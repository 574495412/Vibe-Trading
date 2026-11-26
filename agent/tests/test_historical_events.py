import numpy as np
import pandas as pd
import pytest
from backtest.loaders.historical_events import EVENT_FIELDS,score_historical_events,enrich_with_historical_events


def events(*rows):
    result=[]
    for values in rows:
        row=dict(event_id='story',version_id='v1',published_at='2023-11-22T14:00:00-05:00',available_at='2023-11-22T15:00:00-05:00',
                 symbol='*',event_type='policy',score=-1.,source_url='https://example.org/official',content_sha256='a'*64)
        row.update(values);result.append(row)
    return pd.DataFrame(result,columns=EVENT_FIELDS)

def coverage(symbol='*'):
    return pd.DataFrame([dict(symbol=symbol,start_at='2023-01-01T00:00:00Z',end_at='2024-12-31T23:59:59Z')])

def score(frame,dates,**kwargs):
    return score_historical_events(frame,pd.DatetimeIndex(dates),coverage=coverage(),**kwargs)

def test_intraday_release_and_availability_both_obey_actual_close():
    dates=['2023-11-22','2023-11-24'];frame=events({})
    result=score(frame,dates)
    assert result.score.iloc[0]<0 and result.event_count.iloc[0]==1
    delayed=events(dict(available_at='2023-11-22T21:30:00Z'))
    other=score(delayed,dates)
    assert other.score.iloc[0]==0 and other.score.iloc[1]<0

def test_early_close_and_weekend_are_not_fixed_16_hour_cutoffs():
    frame=events(dict(published_at='2023-11-24T13:30:00-05:00',available_at='2023-11-24T13:31:00-05:00'))
    result=score(frame,['2023-11-24','2023-11-27'])
    assert result.score.iloc[0]==0 and result.score.iloc[1]<0
    assert result.decision_close.iloc[0]==pd.Timestamp('2023-11-24T18:00:00Z')

def test_utc_and_new_york_representations_are_equivalent():
    original=events({});other=original.copy()
    for name in ['published_at','available_at']:other[name]=pd.to_datetime(other[name],utc=True)
    pd.testing.assert_frame_equal(score(original,['2023-11-22']),score(other,['2023-11-22']),check_exact=True)

def test_exact_duplicate_does_not_multiply_event_pressure():
    frame=events({});duplicated=pd.concat([frame,frame],ignore_index=True)
    pd.testing.assert_frame_equal(score(frame,['2023-11-22']),score(duplicated,['2023-11-22']),check_exact=True)

def test_revision_supersedes_only_after_its_own_availability():
    frame=events({},dict(version_id='v2',available_at='2023-11-27T12:00:00-05:00',score=1.,content_sha256='b'*64))
    result=score(frame,['2023-11-22','2023-11-27'])
    assert result.score.iloc[0]<0 and result.score.iloc[1]>0
    assert result.event_count.tolist()==[1,1]
    assert result.selected_versions.iloc[0]==(('story','v1'),)

def test_future_new_story_or_revision_cannot_change_prefix():
    base=events({});later=events(dict(event_id='future',published_at='2023-11-28T10:00:00-05:00',available_at='2023-11-28T11:00:00-05:00'),dict(version_id='v2',available_at='2023-11-28T12:00:00-05:00',score=1.,content_sha256='c'*64))
    dates=['2023-11-22','2023-11-24','2023-11-27']
    pd.testing.assert_frame_equal(score(base,dates),score(pd.concat([base,later]),dates),check_exact=True)

def test_absent_coverage_unknown_versus_complete_no_event_zero():
    empty=events();dates=pd.DatetimeIndex(['2023-11-22'])
    unknown=score_historical_events(empty,dates);complete=score(empty,dates)
    assert unknown.score.isna().all() and complete.score.eq(0).all()
    assert complete.coverage_complete.all() and not unknown.coverage_complete.any()

def test_coverage_hole_is_not_filled_by_neighboring_intervals():
    spans=pd.DataFrame([dict(symbol='*',start_at='2023-01-01T00:00Z',end_at='2023-11-15T00:00Z'),dict(symbol='*',start_at='2023-11-16T00:00Z',end_at='2023-12-31T00:00Z')])
    result=score_historical_events(events(),pd.DatetimeIndex(['2023-11-22']),coverage=spans)
    assert result.score.isna().all()

def test_market_coverage_does_not_certify_company_news_coverage():
    frame=events(dict(symbol='A.US'));dates=pd.DatetimeIndex(['2023-11-22'])
    result=score_historical_events(frame,dates,symbol='A.US',coverage=coverage())
    assert result.score.isna().all()
    company=score_historical_events(frame,dates,symbol='A.US',coverage=coverage('A.US'))
    assert company.score.iloc[0]<0

def test_company_enrichment_does_not_spill_into_another_stock():
    dates=pd.DatetimeIndex(['2023-11-22']);data={s:pd.DataFrame(dict(close=[100.]),index=dates) for s in ['A.US','B.US']}
    spans=pd.concat([coverage('A.US'),coverage('B.US')],ignore_index=True)
    result=enrich_with_historical_events(data,events(dict(symbol='A.US')),coverage=spans)
    assert result['A.US'].event_score.iloc[0]<0 and result['B.US'].event_score.iloc[0]==0
    assert list(data['A.US'])==['close']

@pytest.mark.parametrize('field',['published_at','available_at'])
def test_naive_event_timestamps_rejected(field):
    with pytest.raises(ValueError,match='timezone'):score(events({field:'2023-11-22T15:00:00'}),['2023-11-22'])

def test_conflicting_versions_rejected():
    frame=events({},dict(score=.5))
    with pytest.raises(ValueError,match='Conflicting'):score(frame,['2023-11-22'])

def test_invalid_clock_or_score_rejected():
    with pytest.raises(ValueError,match='precede'):score(events(dict(available_at='2023-11-22T12:00:00-05:00')),['2023-11-22'])
    with pytest.raises(ValueError,match='Finite'):score(events(dict(score=np.inf)),['2023-11-22'])
    with pytest.raises(ValueError,match='sessions'):score(events({}),['2023-11-23'])

def test_expiry_and_decay_follow_elapsed_time_not_future_labels():
    result=score(events({}),['2023-11-22','2023-11-24','2023-12-26'])
    assert abs(result.score.iloc[0])>abs(result.score.iloc[1])>0 and result.score.iloc[2]==0
