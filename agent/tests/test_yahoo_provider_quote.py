"""Provider-price retention, cache/currency separation and explicit limitations."""
from copy import deepcopy

import pytest

from backtest.loaders import yahoo_client as client
from backtest.loaders import yahoo_loader as loader


def payload(currency="USD"):
    return {"chart": {"result": [{"meta": {"currency": currency}, "timestamp": [1577965800],
        "indicators": {"quote": [{"open": [75.], "high": [76.], "low": [74.], "close": [75.5], "volume": [1234]}],
                       "adjclose": [{"adjclose": [37.75]}]}}], "error": None}}


def test_provider_quote_does_not_apply_dividend_factor_or_invent_nominal_units(monkeypatch):
    data = payload()
    original = deepcopy(data)
    monkeypatch.setattr(client, "throttled_get_json", lambda *a, **k: data)
    adjusted, currency = client.get_chart("AAPL.US", period1=1, period2=2)
    provider, _ = client.get_chart("AAPL.US", period1=1, period2=2, price_basis="provider_quote")
    assert adjusted[0]["open"] == 37.5 and provider[0]["open"] == 75.
    assert adjusted[0]["volume"] == provider[0]["volume"] == 1234
    # A split-normalized quote remains split-normalized: no invented 4x undo.
    assert provider[0]["close"] == 75.5
    assert data == original and currency == "USD"


@pytest.mark.parametrize("bad", [None, True, "raw", "nominal", [], {}])
def test_invalid_basis_fails_before_any_request(monkeypatch, bad):
    def never(*a, **k): raise AssertionError("No request allowed")
    monkeypatch.setattr(client, "throttled_get_json", never)
    with pytest.raises(ValueError): client.get_chart("XRX.US", price_basis=bad)
    with pytest.raises(ValueError): loader.DataLoader(price_basis=bad)


@pytest.mark.parametrize("field,value", [("volume", None), ("volume", -1), ("volume", float("inf")),
    ("volume", True), ("close", float("nan")), ("open", 0), ("low", 80), ("high", 70), ("open", True)])
def test_bad_provider_values_cannot_become_zeros_or_silent_prices(field, value):
    data = payload()
    data["chart"]["result"][0]["indicators"]["quote"][0][field] = [value]
    with pytest.raises(ValueError): client._parse_chart(data, "XRX", price_basis="provider_quote")


def test_unobserved_slot_is_not_forward_filled():
    data = payload()
    data["chart"]["result"][0]["indicators"]["quote"][0]["open"] = [None]
    rows, _ = client._parse_chart(data, "XRX", price_basis="provider_quote")
    assert rows == []


def test_separate_cache_and_same_currency_normalization(monkeypatch):
    monkeypatch.setattr(client, "throttled_get_json", lambda *a, **k: payload("GBp"))
    calls = []
    def cache(**kw):
        calls.append(kw["source"])
        return kw["fetch"]()
    monkeypatch.setattr(loader, "cached_loader_fetch", cache)
    default = loader.DataLoader().fetch(["ABC.L"], "2020-01-02", "2020-01-02")["ABC.L"]
    quote = loader.DataLoader(price_basis="provider_quote").fetch(["ABC.L"], "2020-01-02", "2020-01-02")["ABC.L"]
    assert calls == ["yahoo", "yahoo_provider_quote_v1"]
    assert default.iloc[0]["open"] == .375 and quote.iloc[0]["open"] == .75
    assert quote.iloc[0]["volume"] == 1234
    assert quote.attrs["nominal_price_units_verified"] is False
    assert quote.attrs["dividend_adjustment_applied"] is False


def test_default_get_chart_call_does_not_change_existing_keyword_contract(monkeypatch):
    calls = []
    def chart(code, *, interval, period1, period2):
        calls.append((code, interval, period1, period2))
        return client._parse_chart(payload(), "XRX")
    monkeypatch.setattr(client, "get_chart", chart)
    frame = loader.DataLoader()._fetch_one("XRX.US", "2020-01-02", "2020-01-02", "1D")
    assert len(calls) == 1 and frame.iloc[0]["open"] == 37.5
