"""Guard economic quarter definitions and preserve meaningful loss improvements."""
from copy import deepcopy
from .readiness_v2 import pair
from .factors import compute


def row(start, end, val, tag='NetIncomeLoss'):
    return {'start': start, 'end': end, 'val': val, 'tag': tag, 'accn': 'same', 'unit': 'USD'}


def test_ytd_and_annual_do_not_replace_missing_current_quarter():
    rows = [row('2024-01-01', '2024-09-30', 300), row('2023-07-01', '2023-09-30', 90)]
    assert pair(rows, '2024-09-30')['status'] == 'UNKNOWN'


def test_53_week_year_comparison_keeps_calendar_shift_and_drops_wrong_season():
    rows = [row('2024-06-30', '2024-09-28', 100), row('2023-07-02', '2023-09-30', 80),
            row('2023-04-02', '2023-07-01', 20)]
    result = pair(rows, '2024-09-28')
    assert result['status'] == 'SAME_FILING_QUARTER_PAIR_AVAILABLE'
    assert result['prior']['value'] == '80'


def test_conflicting_revenue_aliases_stay_unknown_but_equal_duplicates_collapse():
    rows = [row('2024-07-01', '2024-09-30', 100, 'Revenues'),
            row('2024-07-01', '2024-09-30', 100, 'SalesRevenueNet'),
            row('2023-07-01', '2023-09-30', 80, 'Revenues')]
    assert pair(rows, '2024-09-30')['status'] == 'SAME_FILING_QUARTER_PAIR_AVAILABLE'
    rows[1]['val'] = 70
    assert pair(rows, '2024-09-30')['reason'] == 'conflicting_current_quarter'


def test_loss_reduction_is_positive_change_and_missing_revenue_is_not_zero():
    current = pair([row('2024-07-01', '2024-09-30', -10), row('2023-07-01', '2023-09-30', -30)], '2024-09-30')
    record = {'assets_positive_and_unique': True, 'assets': {'value': '200'},
              'fields': {'parent_income': current, 'revenue': {'status': 'UNKNOWN'}}}
    state = {'stale_period_end': False, 'lifecycle_exclusion': None}
    assert compute(record, state) == {'EQ': '0.1', 'SQ': None}
    for field, value in [('stale_period_end', True), ('lifecycle_exclusion', 'old_common_terminated_known_by_asof')]:
        changed = deepcopy(state); changed[field] = value
        assert compute(record, changed) == {'EQ': None, 'SQ': None}
    record['assets']['value'] = '0'
    assert compute(record, state) == {'EQ': None, 'SQ': None}
