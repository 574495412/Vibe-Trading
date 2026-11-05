from datetime import datetime, timezone
from .shares import select, roll_forward


def filing(acc='a', accepted='2023-05-05T20:00:00Z', form='10-Q'):
    return {'form': form, 'reportDate': '2023-03-31', 'accessionNumber': acc,
            'acceptanceDateTime': accepted, 'filingDate': '2023-05-05'}


def fact(acc='a', end='2023-04-20', val=100):
    return {'accn': acc, 'end': end, 'val': val, 'form': '10-Q'}


def clock(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def test_disclosure_delay_prevents_early_use():
    rows = [filing()]; facts = [fact()]
    assert select(rows, facts, clock('2023-05-05T20:59:59'))['status'] == 'UNKNOWN'
    assert select(rows, facts, clock('2023-05-05T21:00:00'))['value'] == '100'


def test_latest_amendment_missing_does_not_reuse_old_fact():
    rows = [filing(), filing('amended', '2023-05-06T20:00:00Z', '10-Q/A')]
    result = select(rows, [fact()], clock('2023-05-08T21:05:00'))
    assert result['accession'] == 'amended'
    assert result['reason'] == 'latest_report_has_no_entitywide_DEI_shares'


def test_identical_duplicates_collapse_but_conflict_remains_unknown():
    at = clock('2023-05-31T20:05:00')
    assert select([filing()], [fact(), fact()], at)['value'] == '100'
    assert select([filing()], [fact(), fact(val=200)], at)['reason'] == 'conflicting_or_invalid_shares'


def test_late_restatement_does_not_overwrite_available_report():
    rows = [filing(), filing('future', '2023-06-06T20:00:00Z', '10-Q/A')]
    assert select(rows, [fact(), {**fact('future', val=200), 'form': '10-Q/A'}],
                  clock('2023-05-31T20:05:00'))['value'] == '100'


def test_stale_future_and_nonfinite_counts_are_unknown():
    assert select([filing()], [fact()], clock('2023-12-31T21:05:00'))['reason'] == 'stale_or_future_share_observation'
    assert select([filing()], [fact(end='2023-05-06')], clock('2023-05-31T20:05:00'))['reason'] == 'invalid_cover_date_or_form'
    assert select([filing()], [fact(val='Infinity')], clock('2023-05-31T20:05:00'))['reason'] == 'conflicting_or_invalid_shares'


def test_split_rolled_once_and_future_event_excluded():
    record = select([filing()], [fact()], clock('2023-05-31T20:05:00'))
    event = {'symbol': 'A', 'session': '2023-05-10', 'kind': 'INTEGER_FORWARD_SPLIT_MODEL', 'ratio': '4'}
    future = {**event, 'session': '2023-06-10', 'ratio': '10'}
    assert roll_forward(record, '2023-05-31', 'A', [event, future])['value'] == '400'


def test_action_on_observation_date_or_nonsimple_action_unknown():
    record = select([filing()], [fact()], clock('2023-05-31T20:05:00'))
    event = {'symbol': 'A', 'session': '2023-04-20', 'kind': 'INTEGER_FORWARD_SPLIT_MODEL', 'ratio': '4'}
    assert roll_forward(record, '2023-05-31', 'A', [event])['reason'] == 'share_observation_on_action_date_clock_unknown'
    assert roll_forward(record, '2023-05-31', 'A', [{**event, 'session': '2023-05-01',
        'kind': 'STRUCTURAL_BREAK_UNKNOWN_PRICE_RETURN'}])['reason'] == 'nonsimple_action_since_share_observation'
