"""Timing and data-contract tests; the official engine owns account math."""

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("official_baseline_signal_adapter", HERE / "signal_adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def panel(end="2025-02-01", tz=None):
    dates = pd.date_range("2024-12-01", end, tz=tz)
    return {
        "BTC-USDT": pd.DataFrame({"close": [100.0 + n for n in range(len(dates))]}, index=dates),
        "ETH-USDT": pd.DataFrame({"close": [1000.0 - n for n in range(len(dates))]}, index=dates),
    }


def test_explicit_mask_starts_january_eighth_and_matches_official_resolver():
    from backtest.rebalance_mask import resolve_rebalance_dates

    dates = pd.date_range("2025-01-01", "2025-02-01")
    mask = adapter.execution_rebalance_mask("2025-01-01", "2025-02-01")
    assert mask == ["2025-01-08", "2025-01-15", "2025-01-22", "2025-01-29"]
    resolved = resolve_rebalance_dates(mask, dates)
    assert sorted(day.date().isoformat() for day in resolved) == mask
    assert all(day.dayofweek == 2 for day in resolved)
    assert resolve_rebalance_dates("W-WED", dates) != resolved


@pytest.mark.parametrize("mode,expected", [
    ("trend", {"BTC-USDT": 0.4, "ETH-USDT": 0.0}),
    ("matched_gross", {"BTC-USDT": 0.2, "ETH-USDT": 0.2}),
    ("fixed80", {"BTC-USDT": 0.4, "ETH-USDT": 0.4}),
])
def test_official_one_bar_shift_places_frozen_weight_on_wednesday(mode, expected):
    from backtest.engines.base import _align

    frames = panel()
    signals = adapter.SignalEngine(mode, end_date="2025-02-01").generate(frames)
    # _align is the actual official function, not a reconstructed shift.
    _, _, _, targets, _ = _align(frames, signals, sorted(frames))
    assert targets.loc[:"2025-01-07"].eq(0).all().all()
    assert targets.loc["2025-01-08"].to_dict() == expected
    row = adapter.formation_decisions(frames, end_date="2025-02-01")[0]
    assert (row["formation_day"], row["reference_day"], row["lookback_day"]) == (
        "2025-01-06", "2025-01-05", "2024-12-08")


def test_monday_and_later_prices_cannot_change_already_formed_wednesday_target():
    frames = panel()
    changed = {symbol: frame.copy() for symbol, frame in frames.items()}
    changed["BTC-USDT"].loc["2025-01-06":, "close"] *= 0.01
    changed["ETH-USDT"].loc["2025-01-06":, "close"] *= 100
    engine = adapter.SignalEngine(end_date="2025-02-01")
    before, after = engine.generate(frames), engine.generate(changed)
    for symbol in frames:
        pd.testing.assert_series_equal(before[symbol].loc[:"2025-01-13"], after[symbol].loc[:"2025-01-13"])


@pytest.mark.parametrize("kind", ["both_gap", "one_gap", "misaligned", "duplicate", "nonmidnight", "nan", "infinite", "zero", "wrong_zone"])
def test_invalid_inputs_fail_closed(kind):
    frames = panel()
    if kind == "both_gap":
        frames = {symbol: frame.drop(pd.Timestamp("2024-12-15")) for symbol, frame in frames.items()}
    elif kind == "one_gap":
        frames["BTC-USDT"] = frames["BTC-USDT"].drop(pd.Timestamp("2024-12-15"))
    elif kind == "misaligned":
        frames["ETH-USDT"].index += pd.Timedelta(days=1)
    elif kind == "duplicate":
        frames["BTC-USDT"] = pd.concat([frames["BTC-USDT"], frames["BTC-USDT"].iloc[-1:]])
    elif kind == "nonmidnight":
        frames["BTC-USDT"].index += pd.Timedelta(hours=1)
    elif kind == "wrong_zone":
        frames["BTC-USDT"].index = frames["BTC-USDT"].index.tz_localize("Asia/Shanghai")
    else:
        frames["BTC-USDT"].loc["2024-12-15", "close"] = {
            "nan": float("nan"), "infinite": float("inf"), "zero": 0,
        }[kind]
    with pytest.raises(ValueError):
        adapter.SignalEngine(end_date="2025-02-01").generate(frames)


def test_naive_loader_dates_and_utc_dates_have_identical_decisions():
    naive = adapter.formation_decisions(panel(), end_date="2025-02-01")
    aware = adapter.formation_decisions(panel(tz="UTC"), end_date="2025-02-01")
    assert naive == aware


def test_exact_zero_momentum_is_cash_and_insufficient_warmup_rejected():
    frames = panel()
    for frame in frames.values():
        frame["close"] = 100.0
    assert all(not any(row["weights"].values()) for row in adapter.formation_decisions(frames, end_date="2025-02-01"))
    short = {symbol: frame.loc["2024-12-10":] for symbol, frame in frames.items()}
    with pytest.raises(ValueError, match="warmup"):
        adapter.SignalEngine(end_date="2025-02-01").generate(short)


def test_real_archived_prices_match_all_existing_frozen_decisions():
    root = HERE.parents[1]
    source = root / "agent/research/crypto_factor_promotion_20261104/historical_execution_20261105_v1"
    frames = {}
    for symbol in ["BTCUSDT", "ETHUSDT"]:
        path = source / "derived" / (symbol + ".csv")
        frame = pd.read_csv(path)
        frame.index = pd.to_datetime(frame.pop("date"))
        frames[symbol] = frame
    original = json.loads((source / "execution/decisions.json").read_text())
    actual = adapter.formation_decisions(frames)
    assert len(actual) == len(original) == 95
    for observed, expected in zip(actual, original):
        for key in ["formation_day", "reference_day", "lookback_day"]:
            assert observed[key] == expected[key]
        assert observed["weights"] == {symbol: float(value) for symbol, value in expected["weights"].items()}
        for symbol in frames:
            assert observed["scores"][symbol] == pytest.approx(float(expected["scores"][symbol]), abs=1e-12)
