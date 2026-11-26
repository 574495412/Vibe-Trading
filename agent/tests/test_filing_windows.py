import pandas as pd
import pytest

from backtest.loaders.filing_windows import admitted_filing_windows


def schedule():
    dates = pd.bdate_range('2026-03-16', periods=10)
    values = pd.Series(dates.tz_localize('Asia/Hong_Kong') + pd.Timedelta(hours=16), index=dates)
    return values


def event(news='1', stamp='2026-03-16T08:30:00+00:00'):
    return {'stock_code': '00700', 'news_id': news, 'language': 'E', 'release_utc': stamp,
            'historical_vintage_certified': False, 'historical_revision_clock': None}


def run(records, **kwargs):
    closes = schedule()
    return admitted_filing_windows(records, session_closes=closes, decision_clocks=closes, **kwargs)


def test_after_close_announcement_waits_four_completed_next_closes():
    result = run([event()])
    w = result['windows'][0]
    assert w['sessions'] == ['2026-03-17', '2026-03-18', '2026-03-19', '2026-03-20']
    assert result['chosen'][0]['decision'] == '2026-03-20'
    assert w['available_at'] == '2026-03-16T09:30:00+00:00'
    assert w['historical_revision_clock'] is None


def test_during_session_and_half_day_clocks_are_supplied_not_hardcoded():
    closes = schedule()
    closes.iloc[0] = pd.Timestamp('2026-03-16 12:00', tz='Asia/Hong_Kong')
    result = admitted_filing_windows([event(stamp='2026-03-16T03:00:00+00:00')],
                                    session_closes=closes, decision_clocks=closes)
    assert result['windows'][0]['sessions'][0] == '2026-03-16'
    assert result['chosen'][0]['decision'] == '2026-03-19'


def test_unfinished_later_event_cannot_use_future_closes_or_replace_completed():
    result = run([event(), event('2', '2026-03-23T08:30:00+00:00')])
    at_23 = next(x for x in result['chosen'] if x['decision'] == '2026-03-23')
    assert at_23['news_id'] == '1'
    assert result['chosen'][-1]['news_id'] == '2'
    future = event('3', '2026-03-27T08:30:00+00:00')
    extended = run([event(), event('2', '2026-03-23T08:30:00+00:00'), future])
    assert extended['chosen'] == result['chosen']
    assert extended['skipped'][0]['identity'][1] == '3'


def test_age_and_same_clock_id_tie_are_explicit():
    result = run([event('9'), event('10')], max_age=pd.Timedelta(days=5))
    assert len(result['windows']) == 2
    assert all(x['news_id'] == '10' for x in result['chosen'])
    assert [x['decision'] for x in result['chosen']] == ['2026-03-20']


@pytest.mark.parametrize('options', [{'reaction_closes': 1}, {'lag': pd.Timedelta(hours=-1)},
                                     {'max_age': pd.Timedelta(days=0)}, {'lag': pd.NaT}, {'max_age': pd.NaT}])
def test_invalid_parameters_rejected(options):
    with pytest.raises(ValueError):
        run([event()], **options)


def test_naive_duplicate_or_nonchronological_inputs_rejected():
    with pytest.raises(ValueError):
        run([event(), event()])
    with pytest.raises(ValueError):
        run([event(stamp='2026-03-16 08:30')])
    closes = schedule()
    with pytest.raises(ValueError):
        admitted_filing_windows([event()], session_closes=closes.iloc[::-1], decision_clocks=closes)
    with pytest.raises(ValueError):
        admitted_filing_windows([event()], session_closes=closes.dt.tz_localize(None), decision_clocks=closes)
    with pytest.raises(ValueError):
        admitted_filing_windows([event()], session_closes=closes.reset_index(drop=True), decision_clocks=closes)


def test_truncating_calendar_and_decisions_preserves_past_admission():
    full = run([event(), event('2', '2026-03-23T08:30:00+00:00')])
    closes = schedule().iloc[:6]
    cut = admitted_filing_windows([event(), event('2', '2026-03-23T08:30:00+00:00')],
                                 session_closes=closes, decision_clocks=closes)
    assert cut['chosen'] == [x for x in full['chosen'] if x['decision'] <= '2026-03-23']
