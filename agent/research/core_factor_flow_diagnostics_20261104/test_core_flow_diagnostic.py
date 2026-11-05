"""Causality and missingness checks for offline flow diagnostics."""
import numpy as np
import pandas as pd
import pytest

from research.core_factor_flow_diagnostics_20261104.run import daily_from_5m, evaluate, event_ledger
from research.core_factor_flow_diagnostics_20261104.funding_adjust import captured_funding


def test_daily_aggregation_requires_every_five_minute_observation():
    idx = pd.date_range("2025-01-01", periods=288, freq="5min", tz="UTC")
    bars = pd.DataFrame({"close": 100.0, "quote_volume": 10.0,
                         "taker_quote_volume": 6.0}, index=idx)
    assert daily_from_5m(bars).iloc[0].tolist() == [100.0, 2880.0, 1728.0]
    missing = bars.drop(idx[42])
    assert daily_from_5m(missing).iloc[0].isna().all()
    invalid = bars.copy()
    invalid.loc[idx[100], "taker_quote_volume"] = 11.0
    assert daily_from_5m(invalid).iloc[0].isna().all()
    with pytest.raises(ValueError):
        daily_from_5m(bars.drop(columns="taker_quote_volume"))


def test_future_disturbance_cannot_change_prior_fully_observed_ic():
    rng = np.random.default_rng(2026)
    idx = pd.date_range("2025-01-01", "2026-08-31", freq="D", tz="UTC")
    columns = ["BTCUSDT", *[f"TEST_{i:02d}" for i in range(11)]]
    close = pd.DataFrame(np.exp(rng.normal(0, 0.02, (len(idx), 12)).cumsum(axis=0)),
                         index=idx, columns=columns)
    quote = pd.DataFrame(1000.0, index=idx, columns=columns)
    buy = pd.DataFrame(rng.uniform(300, 700, close.shape), index=idx, columns=columns)
    daily = {"close": close, "quote_volume": quote, "taker_buy_quote_volume": buy}
    before = evaluate(daily)
    changed = {k: v.copy() for k, v in daily.items()}
    for frame in changed.values():
        frame.loc["2026-01-01":] *= 1.3
    after = evaluate(changed)
    limit = "2025-12-24"
    pd.testing.assert_frame_equal(before[before.decision_utc < limit].reset_index(drop=True),
                                  after[after.decision_utc < limit].reset_index(drop=True))


def test_event_selection_is_not_replaced_by_future_available_prices():
    decision = pd.Timestamp("2025-03-17 00:05", tz="UTC")
    columns = [f"TEST_{i:02d}" for i in range(10)]
    scores = {"factor": pd.DataFrame([list(range(10))], index=[decision], columns=columns)}
    times = pd.DatetimeIndex([decision + pd.Timedelta(minutes=5), decision + pd.Timedelta(days=7, minutes=5)])
    prices = pd.DataFrame(100.0, index=times, columns=columns)
    prices.loc[times[-1], "TEST_09"] = np.nan
    events, legs = event_ledger(scores, prices)
    assert events.iloc[0].status == "unknown_price"
    assert pd.isna(events.iloc[0].price_pnl_after_model_fees_excluding_funding)
    assert "TEST_09" in set(legs.symbol)
    prices.loc[times[-1], "TEST_09"] = 100
    events, _ = event_ledger(scores, prices)
    assert events.iloc[0].status == "fee_only_funding_unknown"
    assert events.iloc[0].price_pnl_after_model_fees_excluding_funding == pytest.approx(-0.0026)


def test_observed_funding_requires_bracketing_and_no_large_gaps():
    index = pd.date_range("2025-01-01", periods=8, freq="8h", tz="UTC")
    frame = pd.DataFrame({"funding_rate": 0.001, "mark": 100.0}, index=index)
    start, end = index[1] + pd.Timedelta(minutes=10), index[5] + pd.Timedelta(minutes=10)
    assert captured_funding(frame, start, end, 100.0, 0.5, 1) == pytest.approx(-0.002)
    assert captured_funding(frame.drop(index[3]), start, end, 100.0, 0.5, 1) is None
    assert captured_funding(frame.iloc[2:], start, end, 100.0, 0.5, 1) is None
