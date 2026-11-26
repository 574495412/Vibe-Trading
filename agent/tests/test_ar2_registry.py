"""AR2 provenance, low-friction sign and public Registry input contract."""
import numpy as np
import pandas as pd
import pytest
from src.factors.registry import Registry, SkipAlpha


def test_ar2_registry_retains_research_and_source_sign_boundary():
    registry = Registry()
    metadata = registry.get('core_equity_neg_ar2_spread_month').meta
    assert metadata['stage'] == 'research'
    assert metadata['decay_horizon'] == 21 and metadata['frequency'] == ['1M']
    assert metadata['extras_required'] == ['ar2_highlowclose_spread_month']
    assert 'local return hypothesis' in metadata['notes']
    assert registry.health()['failed'] == 0


def test_ar2_registry_preserves_valid_zero_and_rejects_bad_measurement():
    dates = pd.date_range('2024-01-31', periods=3, freq='ME')
    spread = pd.DataFrame({'A': [.01, 0., np.nan], 'B': [-.01, .02, .03]}, index=dates)
    close = pd.DataFrame(100., index=dates, columns=spread.columns)
    close.iloc[-1, 1] = 0.
    actual = Registry().compute('core_equity_neg_ar2_spread_month',
                               dict(close=close, ar2_highlowclose_spread_month=spread))
    expected = pd.DataFrame({'A': [-.01, 0., np.nan], 'B': [np.nan, -.02, np.nan]}, index=dates)
    pd.testing.assert_frame_equal(actual, expected)


def test_ar2_registry_requires_owned_input_field():
    close = pd.DataFrame({'A': [100., 101.]}, index=pd.date_range('2024-01-01', periods=2))
    with pytest.raises(SkipAlpha, match='missing extras'):
        Registry().compute('core_equity_neg_ar2_spread_month', {'close': close})
