"""Optional raw history must keep data/code, cache namespaces and units apart."""
import hashlib
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest

from backtest.loaders import sina_compressed as mod
from backtest.loaders.sina_loader import DataLoader


def bars():
    return [dict(date="2020-08-28T00:00:00.000Z", open=504.05, high=505.77, low=498.31, close=499.23, volume=46907479),
            dict(date="2020-08-31T00:00:00.000Z", open=127.58, high=131., low=126., close=129.04, volume=225702688)]


def test_raw_units_and_utc_days_are_preserved_across_split_sized_gap():
    with patch.object(mod, "_decode_payload", return_value=bars()):
        frame = mod.compressed_to_frame('var KLC_K2_AAPL="K2/abc+";', "2020-01-01", "2020-12-31")
    assert frame.index.equals(pd.DatetimeIndex(["2020-08-28", "2020-08-31"], name="trade_date"))
    assert frame.close.tolist() == [499.23, 129.04]
    assert frame.volume.tolist() == [46907479, 225702688]
    assert frame.attrs["adjustment"] == "raw"


@pytest.mark.parametrize("raw", ['var x="K2/abc"; alert(1);', 'var x=d("abc");', 'var x="abc;evil";',
                                 '<html>refused</html>', 'var x="a\\u0022b";', 'var x="";'])
def test_rejects_nondata_wrappers_before_any_javascript_runtime(raw):
    with patch.object(mod, "_decode_payload") as decode, pytest.raises(ValueError):
        mod.compressed_to_frame(raw, "2020-01-01", "2020-12-31")
    decode.assert_not_called()


@pytest.mark.parametrize("broken", [bars()[::-1], [bars()[0], bars()[0]],
    [dict(bars()[0], date="2020-08-28T01:00:00Z")], [dict(bars()[0], volume=-1)],
    [dict(bars()[0], close=float("nan"))], [dict(date="2020-08-28")], "not bars"])
def test_rejects_malformed_axes_and_nonfinite_or_incomplete_values(broken):
    with patch.object(mod, "_decode_payload", return_value=broken), pytest.raises(ValueError):
        mod.compressed_to_frame('var x="K2/abc";', "2020-01-01", "2020-12-31")


def test_dependency_is_read_as_literal_and_changed_decoder_fails(tmp_path, monkeypatch):
    package = tmp_path / "akshare"
    (package / "stock").mkdir(parents=True)
    source = package / "stock/cons.py"
    source.write_text('raise RuntimeError("must never import this module")\nzh_js_decode="known decoder"\n')
    monkeypatch.setattr(mod.importlib.util, "find_spec", lambda name: SimpleNamespace(origin=str(package / "__init__.py")))
    monkeypatch.setattr(mod, "DECODER_SHA256", hashlib.sha256(b"known decoder").hexdigest())
    assert mod._decoder_literal() == "known decoder"
    source.write_text('zh_js_decode="changed decoder"\n')
    with pytest.raises(ValueError, match="reviewed bytes"):
        mod._decoder_literal()


def test_opt_in_backend_uses_separate_cache_namespace_and_no_adjustment_request(monkeypatch):
    from backtest.loaders import sina_loader
    monkeypatch.setenv("VIBE_TRADING_DATA_CACHE", "false")
    frame = pd.DataFrame(bars()).drop(columns="date")
    response = SimpleNamespace(text='var x="K2/abc";', raise_for_status=lambda: None)
    def cached(**kwargs):
        assert kwargs["source"] == "sina_compressed_raw_v1"
        return kwargs["fetch"]()
    with patch.object(sina_loader, "cached_loader_fetch", side_effect=cached), \
         patch.object(sina_loader, "throttled_get", return_value=response) as request, \
         patch.object(mod, "compressed_to_frame", return_value=frame):
        result = DataLoader(history_backend="compressed_raw").fetch(["AAPL.US"], "2020-01-01", "2020-12-31")
    assert "AAPL.US" in result
    assert request.call_count == 1
    assert request.call_args.args[0].endswith("/staticdata/us/AAPL")
    assert "params" not in request.call_args.kwargs
    assert DataLoader().history_backend == "jsonp"
    with pytest.raises(ValueError):
        DataLoader(history_backend="adjusted")


def test_optional_loader_filters_invalid_observed_bars_without_fabricating_prices():
    from backtest.loaders import sina_loader
    values = bars()
    values[0]["low"] = 600.0
    response = SimpleNamespace(text='var x="K2/abc";', raise_for_status=lambda: None)
    with patch.object(sina_loader, "throttled_get", return_value=response), \
         patch.object(mod, "_decode_payload", return_value=values):
        # Exercise the owning raw fetch so no previous cache can supply a row.
        frame = DataLoader(history_backend="compressed_raw")._fetch_one("AAPL.US", "2020-01-01", "2020-12-31")
    assert list(frame.index) == [pd.Timestamp("2020-08-31")]
    assert frame.close.iloc[0] == 129.04 and frame.volume.iloc[0] == 225702688
