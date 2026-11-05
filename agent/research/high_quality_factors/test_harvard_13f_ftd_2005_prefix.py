"""Post-hoc prefix sensitivity preserves collisions and strict filing dates."""
import pytest
from research.high_quality_factors.harvard_13f_ftd_2005_prefix import classify_prefixes


def test_prefix_collisions_and_strict_filing_cutoff():
    targets = [('2005-02-28', '123456789'), ('2005-03-31', '123456780'),
               ('2005-03-31', '999999999')]
    records = [('12345678', 20041231, 20050228), ('99999999', 20050401, 20050301)]
    result = classify_prefixes(targets, records)
    assert result['counts'] == {'at_least_one_prior_prefix_match': 1, 'no_prior_prefix_match': 2}
    assert result['conflicting_full_literal_prefixes'] == 1
    assert result['observations_with_conflicting_full_literal_prefixes'] == 2
    assert result['distinct_report_dates'] == 1


def test_no_short_prefix_or_bad_date_silently_accepted():
    with pytest.raises(ValueError):
        classify_prefixes([('2005-01-31', '123456789')], [('1234567', 20041231, 20050110)])
    with pytest.raises(ValueError):
        classify_prefixes([('2005-01-31', '123456789')], [('12345678', 20040230, 20050110)])
