"""A complete target panel must not prolong delisted-symbol signals."""

import numpy as np
import pandas as pd
import pytest

from backtest.engines.base import _align


def fixture():
    dates = pd.bdate_range("2024-01-01", periods=9)
    data = {"A.US": pd.DataFrame({"close": 10.0}, index=dates[:3]),
            "B.US": pd.DataFrame({"close": 20.0}, index=dates)}
    panel = pd.DataFrame({"A.US": [0.5, 0.5, 0.5, 0., 0., 0., 0., 0., 0.],
                          "B.US": [0.5, 0.5, 0.5, 1., 1., 1., 1., 1., 1.]}, index=dates)
    signals = {s: panel[s].reindex(f.index) for s, f in data.items()}
    return data, panel, signals


def test_union_session_targets_remove_stale_constituent_without_renormalization():
    data, panel, signals = fixture()
    dates, _, _, positions, _ = _align(data, signals, sorted(data), target_panel=panel)
    assert positions.loc[dates[3], "A.US"] == 0.5  # prior close remains observed
    assert positions.loc[dates[4], "A.US"] == 0.0
    assert positions.loc[dates[4], "B.US"] == 1.0
    pd.testing.assert_frame_equal(positions, panel.shift(1).fillna(0.0), check_freq=False)


def test_unavailable_future_calendar_cannot_change_prefix_targets():
    data, panel, signals = fixture()
    _, _, _, full, _ = _align(data, signals, sorted(data), target_panel=panel)
    shorter = {s: f.loc[:panel.index[5]] for s, f in data.items()}
    sig = {s: signals[s].reindex(f.index) for s, f in shorter.items()}
    _, _, _, result, _ = _align(shorter, sig, sorted(shorter), target_panel=panel.iloc[:6])
    pd.testing.assert_frame_equal(full.iloc[:6], result)


@pytest.mark.parametrize("problem", ["missing_date", "missing_symbol", "nan", "leverage", "infinity", "duplicate"])
def test_incomplete_or_invalid_target_contract_fails_closed(problem):
    data, panel, signals = fixture()
    if problem == "missing_date":
        panel = panel.iloc[:-1]
    elif problem == "missing_symbol":
        panel = panel.drop(columns="A.US")
    elif problem == "duplicate":
        panel = pd.concat([panel, panel.iloc[-1:]])
    elif problem == "nan":
        panel.iloc[0, 0] = np.nan
    elif problem == "infinity":
        panel.iloc[0, 0] = np.inf
    else:
        panel.iloc[0] = 0.8
    with pytest.raises(ValueError, match="generate_target_panel"):
        _align(data, signals, sorted(data), target_panel=panel)


def test_mixed_market_target_panel_is_rejected():
    data, panel, signals = fixture()
    data["0005.HK"] = data.pop("B.US")
    signals["0005.HK"] = signals.pop("B.US")
    panel = panel.rename(columns={"B.US": "0005.HK"})
    with pytest.raises(ValueError, match="one market"):
        _align(data, signals, sorted(data), target_panel=panel)
