"""Synthetic checks for exact text and conservative filing-date comparisons."""
import pytest

from research.high_quality_factors.harvard_13f_ftd_2005 import classify_matches, valid_date


def test_strict_date_exact_id_and_report_date_order():
    targets = [('2005-02-28', '123456789'), ('2005-03-31', '123456789'),
               ('2005-03-31', '000000001')]
    records = [(1, '123456789', 20041231, 20050228, '13F-HR'),
               (2, '123456789', 20050401, 20050301, '13F-HR'),
               (3, '000000001', 20041231, 20050330, '13F-HR'),
               (4, '000000002', 20041231, 20050330, '13F-HR')]
    result = classify_matches(targets, records)
    assert result['counts'] == {'at_least_one_prior_filing': 2, 'no_prior_filing': 1}
    assert result['months']['2005-02-28']['no_prior_filing'] == 1
    assert result['distinct_report_dates'] == 1


def test_duplicates_are_retained_and_counted_not_identity_verified():
    row = (1, '123456789', 20041231, 20050201, '13F-HR')
    result = classify_matches([('2005-02-28', '123456789')], [row, row])
    assert result['counts']['at_least_one_prior_filing'] == 1
    assert result['duplicate_input_records'] == 1


@pytest.mark.parametrize('value', [None, '20050101', 20050230, 2005011, 20051301])
def test_malformed_dates_do_not_become_historical_proof(value):
    with pytest.raises((ValueError, TypeError)):
        valid_date(value)


def test_no_id_normalization():
    records = [(1, '123456789', 20041231, 20050201, '13F-HR')]
    result = classify_matches([('2005-02-28', '023456789')], records)
    assert result['counts']['no_prior_filing'] == 1
