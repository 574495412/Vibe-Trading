from datetime import date
import pytest

from research.high_quality_factors.multivenue_us_2005_coverage import classify


def test_exact_text_dates_and_ambiguous_or_invalid_rows():
    day, other = date(2005, 2, 1), date(2005, 2, 2)
    targets = [(day, 'A'), (day, 'B'), (day, 'C'), (day, 'D'), (day, 'E')]
    rows = [(day, 'A', 1.0), (day, 'B', 2.0), (day, 'B', 2.0),
            (day, 'C', 0.0), (day, 'D', float('nan')),
            (other, 'E', 10.0), (day, 'e', 10.0)]
    total, sessions = classify(targets, rows)
    assert total == {'target_pairs': 5, 'no_exact_row': 1,
                     'unique_positive_open_row': 1, 'duplicate_or_invalid': 3}
    assert sessions[0]['session'] == '2005-02-01'
    with pytest.raises(ValueError, match='duplicate target'):
        classify([targets[0], targets[0]], rows)
