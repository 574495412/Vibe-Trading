from datetime import date

import pandas as pd
import pytest

from research.high_quality_factors.finsaber_2005_gap_audit import classify, verified_file


def gap(ticker):
    return {'signal_date': '2005-01-31', 'next_session': '2005-02-01',
            'ticker': ticker, 'daily_category': 'missing_open'}


def test_exact_matching_categorizes_without_leaking_values():
    bars = pd.DataFrame([
        (date(2005, 2, 1), 'A', 10.0),
        (date(2005, 2, 1), 'B', float('nan')),
        (date(2005, 2, 1), 'C', 0.0),
        (date(2005, 2, 1), 'D', 1.0),
        (date(2005, 2, 1), 'D', -1.0),
        (date(2005, 2, 2), 'E', 99.0),
    ], columns=['date', 'symbol', 'open'])
    rows, summary = classify([gap(x) for x in ('A', 'A-2000', 'a', 'B', 'C', 'D', 'E')], bars)
    assert summary['total'] == {'no_row': 3, 'multiple_rows': 1,
                                'unique_positive_open': 1, 'unique_invalid_open': 2}
    assert all('open' not in r and 'cik' not in r for r in rows)
    assert len(rows) == 7


def test_duplicate_gap_rejected():
    bars = pd.DataFrame([], columns=['date', 'symbol', 'open'])
    with pytest.raises(ValueError, match='duplicate gap'):
        classify([gap('A'), gap('A')], bars)


def test_hash_mismatch_fails_closed(tmp_path):
    path = tmp_path / 'source'
    path.write_bytes(b'wrong')
    with pytest.raises(ValueError, match='SHA-256'):
        verified_file(path, '0' * 64, 5)


def test_missing_fields_fail_closed():
    with pytest.raises(ValueError, match='missing source columns'):
        classify([gap('A')], pd.DataFrame({'symbol': ['A']}))
