"""Native partial fills, settlement and evidenced suspension boundary behavior."""
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def engine(**overrides):
    return GlobalEquityEngine({"initial_cash": 1000, "position_adjustment": "rebalance",
        "hk_cash_account": True, "hk_require_explicit_lots": True, "hk_lot_sizes": {"0001.HK": 10},
        "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2024-01-01", "2025-03-01")],
        "hk_all_in_fee_bps": 0, "hk_minimum_fee": 1, "slippage_hk": 0,
        "equity_max_previous_volume_fraction": .01, "hk_capacity_execution": "partial", **overrides}, market="hk")


def test_native_partial_buys_and_reductions_reprice_fees_and_keep_t2_cash_locked():
    e = engine()
    index = pd.bdate_range("2025-01-06", periods=4)
    frame = pd.DataFrame({"open": 10., "close": 10., "volume": [2500, 2500, 10000, 10000]}, index=index)
    dates = index[1:]
    target = pd.DataFrame({"0001.HK": [.8, .8, 0.]}, index=dates)
    e._execute_bars(dates, {"0001.HK": frame}, frame.close.to_frame("0001.HK"), target, ["0001.HK"])
    assert [f.signed_quantity for f in e.fill_records] == [20, 20, -40]
    assert [f.fee for f in e.fill_records] == [1, 1, 1]
    assert not e.positions and e.capital == pytest.approx(997)
    assert e.available_cash(dates[-1]) == pytest.approx(598)
    assert any(r["unfilled_quantity"] > 0 for r in e._capacity_decisions)


def test_sub_lot_capacity_produces_no_fill_or_fee_and_strict_default_still_fails():
    e = engine()
    dates = pd.bdate_range("2025-01-06", periods=2)
    frame = pd.DataFrame({"open": 10., "close": 10., "volume": 500}, index=dates)
    e._execute_bars(dates[1:], {"0001.HK": frame}, frame.close.to_frame("0001.HK"),
                    pd.DataFrame({"0001.HK": [.8]}, index=dates[1:]), ["0001.HK"])
    assert not e.fill_records and e.capital == 1000
    strict = engine(hk_capacity_execution="strict")
    with pytest.raises(ValueError, match="UNKNOWN_CAPACITY_LIMIT"):
        strict._execute_bars(dates[1:], {"0001.HK": frame}, frame.close.to_frame("0001.HK"),
                             pd.DataFrame({"0001.HK": [.8]}, index=dates[1:]), ["0001.HK"])


def halt():
    return {"symbol": "0001.HK", "start": "2024-04-02", "notice_date": "2024-04-02",
        "last_trade_date": "2024-03-28", "source": "fixture-suspension-at-open",
        "resume": "2024-04-05", "resumption_notice_date": "2024-04-05", "resumption_source": "fixture-resume"}


@pytest.mark.parametrize("mode,mark", [("last", 10), ("zero", 0)])
def test_native_halt_no_synthetic_fills_and_resumption_volume_has_one_session_embargo(mode, mark):
    e = engine(hk_suspensions=[halt()], hk_suspension_valuation=mode,
               hk_settlement_dates=["2024-03-28", "2024-04-02", "2024-04-03", "2024-04-04", "2024-04-05", "2024-04-08", "2024-04-09", "2024-04-10"])
    e.positions["0001.HK"] = Position("0001.HK", 1, 10, pd.Timestamp("2024-03-28"), 10)
    e.capital = 900
    dates = pd.to_datetime(["2024-04-02", "2024-04-03", "2024-04-04", "2024-04-05", "2024-04-08"])
    frame = pd.DataFrame({"open": [10., 5., 6.], "close": [10., 5., 6.], "volume": 100000},
                         index=pd.to_datetime(["2024-03-28", "2024-04-05", "2024-04-08"]))
    close = frame.close.to_frame("0001.HK").reindex(frame.index.union(dates)).ffill().reindex(dates)
    e._execute_bars(dates, {"0001.HK": frame}, close, pd.DataFrame({"0001.HK": 0.}, index=dates), ["0001.HK"])
    assert [f.timestamp for f in e.fill_records] == [pd.Timestamp("2024-04-08")]
    assert [f.signed_quantity for f in e.fill_records] == [-10]
    assert e.equity_snapshots[0].equity == 900 + 10 * mark
    assert e.capital == 959 and not e.positions
    assert len(e._suspension_journal) == 3


def test_halt_does_not_look_ahead_to_future_resumption_or_permit_terminal_liquidation():
    e = engine(hk_suspensions=[halt()])
    assert e._observed_halt("0001.HK", pd.Timestamp("2024-04-04"))
    assert not e._observed_halt("0001.HK", pd.Timestamp("2024-04-05"))
    with pytest.raises(ValueError, match="UNLIQUIDATED_TERMINAL_SUSPENSION"):
        e.can_liquidate_at_end("0001.HK", pd.Timestamp("2024-04-04"))
    bad = {**halt(), "notice_date": "2024-04-03"}
    with pytest.raises(ValueError, match="announcement clock"):
        engine(hk_suspensions=[bad])


def test_terminal_cannot_bypass_capacity_and_missing_unannounced_bars_fail():
    e = engine()
    frame = pd.DataFrame({"open": 10., "close": 10., "volume": 500}, index=pd.bdate_range("2025-01-06", periods=2))
    e._capacity_frames = {"0001.HK": frame}
    e.positions["0001.HK"] = Position("0001.HK", 1, 10, frame.index[0], 10)
    with pytest.raises(ValueError, match="UNLIQUIDATED_TERMINAL_CAPACITY"):
        e.can_liquidate_at_end("0001.HK", frame.index[-1])
    with pytest.raises(ValueError, match="MISSING_HELD"):
        e.before_rebalance_bar(pd.Timestamp("2025-01-08"), {"0001.HK": frame}, ["0001.HK"])
