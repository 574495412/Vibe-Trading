"""Actual SDK local-time convention and bounded minute-history requests."""
import datetime as dt
import os
import time
from types import SimpleNamespace

import pandas as pd
import pytest

from backtest.loaders.longbridge import _date_windows, _normalize_frame
from backtest.loaders.base import NoAvailableSourceError


def bar(stamp):
    return SimpleNamespace(timestamp=stamp, open=10, high=11, low=9, close=10, volume=100)


@pytest.mark.parametrize("zone,local,expected", [
    ("Asia/Shanghai", "2026-09-30 21:30", "2026-09-30 13:30"),
    ("America/New_York", "2026-01-05 09:30", "2026-01-05 14:30"),
    ("America/New_York", "2026-07-06 09:30", "2026-07-06 13:30"),
])
def test_sdk_naive_local_instants_are_converted_with_date_specific_offset(zone, local, expected):
    old = os.environ.get("TZ")
    try:
        os.environ["TZ"] = zone
        time.tzset()
        frame = _normalize_frame([bar(pd.Timestamp(local))], sdk_local_naive=True)
        assert frame.index[0] == pd.Timestamp(expected)
    finally:
        if old is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old
        time.tzset()


def test_daily_session_labels_use_exchange_date_instead_of_utc_midnight():
    frame = _normalize_frame([bar(pd.Timestamp("2026-09-29 16:00", tz="UTC"))],
                             sdk_local_naive=True, session_timezone="Asia/Hong_Kong")
    assert frame.index[0] == pd.Timestamp("2026-09-30")


def test_minute_history_never_requests_months_as_one_thousand_bar_response():
    windows = _date_windows(dt.date(2026, 9, 1), dt.date(2026, 9, 10), "1m")
    assert len(windows) == 10 and all(a == b for a, b in windows)
    with pytest.raises(NoAvailableSourceError):
        _date_windows(dt.date(2026, 9, 1), dt.date(2026, 10, 1), "1m")


def test_saturated_response_never_enters_the_cache(monkeypatch):
    from backtest.loaders import longbridge as owner
    class Context:
        def __init__(self, config):
            pass
        def history_candlesticks_by_date(self, *args, **kwargs):
            assert kwargs['trade_sessions'] == 'regular'
            return [bar(pd.Timestamp('2026-09-30', tz='UTC'))] * 1000
    sdk = SimpleNamespace(QuoteContext=Context, Period=SimpleNamespace(Min_1='minute'),
                          AdjustType=SimpleNamespace(NoAdjust='raw'),
                          TradeSessions=SimpleNamespace(Intraday='regular'))
    monkeypatch.setattr(owner, '_require_longbridge', lambda: sdk)
    monkeypatch.setattr(owner, 'build_sdk_config', lambda *a, **k: None)
    monkeypatch.setattr(owner, 'loader_cache_get', lambda **k: None)
    cached = []
    monkeypatch.setattr(owner, 'loader_cache_put', lambda **k: cached.append(k))
    loader = owner.LongbridgeLoader.__new__(owner.LongbridgeLoader)
    loader._credential_error = None
    loader._app_key = loader._app_secret = loader._access_token = 'fixture'
    with pytest.raises(NoAvailableSourceError, match='cap'):
        loader.fetch(['AAPL.US'], '2026-09-30', '2026-09-30', interval='1m')
    assert not cached
