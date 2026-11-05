import pandas as pd

from research.high_quality_factors.sec_ownership_longitudinal.audit import normalize_symbols


def test_only_paired_enclosing_quotes_are_removed():
    source = pd.Series([' A ', '"A"', '"""A"""', '"A', 'A"', '""A"',
                        '"AMEX ""FVE"""', None])
    actual = normalize_symbols(source)
    assert actual.tolist()[:-1] == ['A', 'A', 'A', '"A', 'A"', '"A', 'AMEX ""FVE""']
    assert pd.isna(actual.iloc[-1])


def test_empty_quotes_never_turn_into_ticker():
    source = pd.Series(['""', '""""', '"', None])
    actual = normalize_symbols(source)
    assert actual.tolist()[:-1] == ['', '', '"']
    assert pd.isna(actual.iloc[-1])
