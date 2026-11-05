from datetime import datetime, timezone
from decimal import Decimal as D
import pytest
from research.broad_cash_combinations_20261105_v1.formation import (
    percentile, industry_ranks, selection, known_terminal,
)


def test_signed_values_and_ties_keep_information():
    assert percentile({'b': -2, 'a': -2, 'c': 3}) == {'a': D('.375'), 'b': D('.375'), 'c': D('.75')}
    with pytest.raises(ValueError):
        percentile({'bad': float('nan')})


def test_common_mask_does_not_let_one_factor_use_a_different_reference():
    values = {'a': {'F': 0, 'I': 5}, 'b': {'F': 1, 'I': 3}, 'c': {'F': 100, 'I': None}}
    ranks, included, _, _ = industry_ranks(values, dict.fromkeys(values, 'S'), ['F', 'I'], 2)
    assert included == {'a', 'b'}
    assert ranks['F']['b'] == ranks['I']['a'] == D(2) / D(3)
    assert 'c' not in ranks['F']


def test_small_industry_stays_unknown_instead_of_getting_a_global_fallback():
    values = {'a': {'Q': 100}, 'b': {'Q': 1}, 'c': {'Q': 2}}
    ranks, included, excluded, _ = industry_ranks(values, {'a': 'small', 'b': 'big', 'c': 'big'}, ['Q'], 2)
    assert included == {'b', 'c'} and excluded['a'] == 'industry_reference_below_2'
    assert 'a' not in ranks['Q']


def test_multiclass_issuer_gets_one_slot_and_missing_slots_remain_cash():
    result = selection({'001': D(1), '002': D(1)}, {'001': ['AA', 'AB'], '002': ['B']}, ['AA', 'AB', 'B'], top=50)
    assert result['selected_issuers'] == ['001', '002']
    assert result['weights'] == {'AA': '0.01', 'AB': '0.01', 'B': '0.02'}
    assert D(result['target_gross']) == D('.04')


def test_equal_scores_do_not_use_future_price_or_symbol_performance():
    result = selection({'002': D('.5'), '001': D('.5')}, {'001': ['Z'], '002': ['A']}, ['Z', 'A'], top=1)
    assert result['selected_issuers'] == ['001'] and D(result['weights']['A']) == 0


def test_terminal_event_must_be_effective_and_public_by_decision():
    event = {'old_common_terminates': True, 'effective_date': '2026-08-04',
        'source': {'research_available_at_with_one_hour_lag': '2026-08-05T10:00:00+00:00'}}
    assert not known_terminal(event, datetime(2026, 8, 4, 21, 5, tzinfo=timezone.utc))
    assert known_terminal(event, datetime(2026, 8, 5, 21, 5, tzinfo=timezone.utc))
    event['effective_date'] = '2026-10-01'
    assert not known_terminal(event, datetime(2026, 9, 30, 21, 5, tzinfo=timezone.utc))
    event['source']['research_available_at_with_one_hour_lag'] = None
    assert not known_terminal(event, datetime(2026, 11, 1, tzinfo=timezone.utc))
