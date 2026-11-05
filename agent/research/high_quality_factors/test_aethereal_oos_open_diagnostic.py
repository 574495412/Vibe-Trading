import pandas as pd
import pytest

from research.high_quality_factors.aethereal_oos_open_diagnostic import _active_members, _open_status


def test_open_ended_membership_and_exclusive_end():
    members = pd.DataFrame({'ticker': ['A', 'B', 'C'],
        'start': pd.to_datetime(['2020-01-01', '2020-01-01', '2020-01-01']),
        'end': pd.to_datetime([None, '2022-01-31', '2022-02-01'])})
    assert _active_members(members, pd.Timestamp('2022-01-31')).tolist() == ['A', 'C']


def test_overlapping_membership_is_rejected():
    members = pd.DataFrame({'ticker': ['A', 'A'],
        'start': pd.to_datetime(['2020-01-01', '2021-01-01']), 'end': pd.to_datetime([None, None])})
    with pytest.raises(ValueError, match='ambiguous'):
        _active_members(members, pd.Timestamp('2022-01-31'))


def test_open_status_never_infers_duplicate_or_invalid_observation():
    assert _open_status([])[0] == 'no_row'
    assert _open_status([(3.0, 'x'), (3.0, 'x')])[0] == 'multiple_rows'
    assert _open_status([(float('nan'), 'x')])[0] == 'invalid_open'
    assert _open_status([(0.0, 'x')])[0] == 'invalid_open'
    assert _open_status([(3.0, 'x')]) == ('valid', 3.0, 'x')
