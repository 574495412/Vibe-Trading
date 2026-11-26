"""Trading costs can reverse a price win; keep both metric definitions explicit."""

from dataclasses import replace

import pandas as pd
from backtest.metrics import calc_metrics, net_trade_stats, win_rate_and_stats
from backtest.models import TradeRecord


def trade(pnl, commission):
    return TradeRecord("TEST.US", 1, 100, 100 + pnl, pd.Timestamp("2026-01-01"),
                       pd.Timestamp("2026-01-02"), 1, 1, pnl, pnl, "signal", 1, commission)


def test_costs_reverse_a_gross_winner_without_mutating_native_records():
    trades = [trade(1, 2), trade(8, 2), trade(-3, 2), trade(2, 2)]
    before = list(trades)
    assert win_rate_and_stats(trades)["win_rate"] == 0.75
    stats = net_trade_stats(trades)
    assert stats["net_win_rate"] == 0.25
    assert stats["net_profit_factor"] == 1
    assert stats["net_profit_loss_ratio"] == 2
    assert stats["net_closed_trade_pnl"] == 0
    assert stats["net_max_consecutive_loss"] == 1
    assert trades == before


def test_no_trades_and_no_loss_are_distinct_from_zero_wins():
    assert net_trade_stats([])["net_win_rate"] is None
    assert net_trade_stats([trade(1, 2)])["net_win_rate"] == 0
    assert net_trade_stats([trade(3, 2)])["net_profit_factor"] is None
    assert net_trade_stats([trade(2, 2)])["net_win_rate"] == 0


def test_allocated_fees_are_counted_once_across_partial_reductions():
    whole = trade(10, 4)
    slices = [replace(whole, size=0.25, pnl=2.5, commission=1),
              replace(whole, size=0.75, pnl=7.5, commission=3)]
    assert net_trade_stats(slices)["net_closed_trade_pnl"] == net_trade_stats([whole])["net_closed_trade_pnl"]


def test_metrics_csv_payload_contains_both_price_and_fee_adjusted_win_rates():
    equity = pd.Series([100, 99], index=pd.date_range("2026-01-01", periods=2))
    result = calc_metrics(equity, [trade(1, 2)], initial_cash=100)
    assert result["win_rate"] == 1
    assert result["net_win_rate"] == 0
    assert result["net_closed_trade_pnl"] == -1
    empty = calc_metrics(pd.Series(dtype=float), [], initial_cash=100)
    assert empty["net_win_rate"] is None
    assert empty["net_closed_trade_pnl"] == 0
