import numpy as np
import pandas as pd
import pytest

from src.factors.registry import Registry


def test_event_window_returns_are_subtracted_and_missing_quotes_stay_missing():
    dates = pd.date_range("2024-01-31", periods=2, freq="ME")
    panel = {
        key: pd.DataFrame({"A": values, "B": values}, index=dates)
        for key, values in {
            "close": [115.0, 100.0],
            "event_stock_start": [100.0, 100.0],
            "event_benchmark_end": [102.0, np.nan],
            "event_benchmark_start": [100.0, 100.0],
        }.items()
    }
    result = Registry().compute("core_filing_response_excess_return", panel)
    assert result.at[dates[0], "A"] == pytest.approx(0.13)
    assert np.isnan(result.at[dates[1], "A"])


def test_hk_metadata_and_currency_scale_invariance_keep_existing_formula():
    registry = Registry()
    assert registry.get('core_filing_response_excess_return').meta['universe'] == ['equity_us', 'equity_hk']
    dates = pd.date_range('2024-01-31', periods=2, freq='ME')
    panel = {name: pd.DataFrame({'0700.HK': values}, index=dates) for name, values in {
        'close': [210., 240.], 'event_stock_start': [200., 200.],
        'event_benchmark_start': [20., 20.], 'event_benchmark_end': [19., 21.]}.items()}
    actual = registry.compute('core_filing_response_excess_return', panel)
    np.testing.assert_allclose(actual['0700.HK'], [.10, .15], atol=1e-14)
    scaled = {k: f * (7.8 if k in {'close', 'event_stock_start'} else 4.) for k, f in panel.items()}
    pd.testing.assert_frame_equal(actual, registry.compute('core_filing_response_excess_return', scaled))
