"""Complete-position statistics must not turn partial wins or open losses into victories."""

import json
import pandas as pd
import pytest
from backtest.campaigns import campaign_report
from backtest.metrics import calc_metrics, net_trade_stats
from backtest.models import FillRecord, TradeRecord
from backtest.engines.global_equity import GlobalEquityEngine

D = pd.date_range("2026-01-01", periods=8)


def fill(i, action, q, fee=0, symbol="A.US", reason="signal"):
    return FillRecord(symbol, D[i], i, action, q, abs(q) * 100, 100, fee, abs(q) * 100, reason)


def trade(entry, end, pnl, fee=0, symbol="A.US", direction=1):
    return TradeRecord(symbol, direction, 100, 100 + pnl, D[entry], D[end], 1, 1, pnl, pnl, "signal", end - entry, fee)


def test_many_profitable_partial_exits_are_one_losing_campaign():
    fills = [fill(0, "open", 10, 2), fill(1, "reduce", -3, 1), fill(2, "reduce", -3, 1), fill(3, "close", -4, 1)]
    trades = [trade(0, 1, 5, 1.6), trade(0, 2, 5, 1.6), trade(0, 3, -20, 1.8)]
    out = campaign_report(trades, fills)
    m = out["metrics"]
    assert net_trade_stats(trades)["net_win_rate"] == pytest.approx(2 / 3)
    assert m["campaign_evidence_complete"] == 1 and m["closed_campaign_count"] == 1
    assert m["net_campaign_win_rate"] == 0 and m["net_campaign_closed_pnl"] == -15
    assert out["campaigns"][0]["trade_indices"] == [0, 1, 2]


def test_scaling_in_does_not_create_a_second_campaign_and_fees_reverse_win():
    out = campaign_report(
        [trade(0, 3, 2, 4)], [fill(0, "open", 2, 1), fill(1, "increase", 3, 1), fill(3, "close", -5, 2)]
    )
    assert out["metrics"]["closed_campaign_count"] == 1
    assert out["metrics"]["net_campaign_win_rate"] == 0
    assert out["metrics"]["net_campaign_closed_pnl"] == -2


def test_open_campaign_without_any_partial_exit_is_visible():
    out = campaign_report([], [fill(0, "open", 3, 1)])
    assert out["metrics"]["campaign_evidence_complete"] == 1
    assert out["metrics"]["closed_campaign_count"] == 0 and out["metrics"]["open_campaign_count"] == 1
    assert out["metrics"]["net_campaign_win_rate"] is None


def test_partial_loss_is_not_a_completed_round_trip():
    out = campaign_report([trade(0, 1, -10, 2)], [fill(0, "open", 10, 2), fill(1, "reduce", -5, 1)])
    assert out["metrics"]["closed_campaign_count"] == 0
    assert out["metrics"]["open_campaign_count"] == 1 and out["metrics"]["net_campaign_win_rate"] is None
    assert out["campaigns"][0]["net_realized_trading_pnl"] == -12


def test_natural_and_terminal_loss_both_count_in_denominator():
    fills = [
        fill(0, "open", 1),
        fill(1, "close", -1),
        fill(2, "open", 1),
        fill(3, "close", -1, reason="end_of_backtest"),
    ]
    out = campaign_report([trade(0, 1, 5), trade(2, 3, -10)], fills)
    assert out["metrics"]["net_campaign_win_rate"] == 0.5
    assert out["metrics"]["campaign_terminal_count"] == 1
    assert out["metrics"]["net_campaign_profit_factor"] == 0.5


def test_breakeven_is_in_the_denominator_not_a_win():
    fills = [fill(0, "open", 1, symbol=s) for s in ["A.US", "B.US", "C.US"]] + [
        fill(1, "close", -1, symbol=s) for s in ["A.US", "B.US", "C.US"]
    ]
    trades = [trade(0, 1, pnl, symbol=s) for s, pnl in zip(["A.US", "B.US", "C.US"], [5, 0, -2], strict=True)]
    assert campaign_report(trades, fills)["metrics"]["net_campaign_win_rate"] == pytest.approx(1 / 3)


def test_long_and_short_lifecycles_of_same_symbol_have_separate_keys():
    fills = [fill(0, "open", 1, 1), fill(0, "open", -1, 1), fill(1, "close", -1, 1), fill(1, "close", 1, 1)]
    out = campaign_report([trade(0, 1, 5, 2), trade(0, 1, -2, 2, direction=-1)], fills)
    assert out["metrics"]["campaign_evidence_complete"] == 1 and out["metrics"]["closed_campaign_count"] == 2
    assert out["metrics"]["net_campaign_win_rate"] == 0.5


def test_split_share_changes_do_not_create_or_close_a_campaign():
    out = campaign_report(
        [trade(0, 1, 5), trade(0, 3, -1)], [fill(0, "open", 1), fill(1, "reduce", -1), fill(3, "close", -1)]
    )
    assert out["metrics"]["campaign_evidence_complete"] == 1 and out["metrics"]["closed_campaign_count"] == 1
    assert out["metrics"]["net_campaign_closed_pnl"] == 4


@pytest.mark.parametrize(
    "trades,fills",
    [
        ([trade(0, 1, 5)], None),
        ([trade(0, 1, 5)], [fill(1, "close", -1)]),
        ([trade(0, 1, 5, 1)], [fill(0, "open", 1), fill(1, "close", -1)]),
        ([trade(0, 1, 5)], [fill(1, "close", -1), fill(0, "open", 1)]),
        ([trade(0, 1, float("nan"))], [fill(0, "open", 1), fill(1, "close", -1)]),
        ([trade(0, 1, 5)], [fill(0, "open", 1, -1), fill(1, "close", -1)]),
        ([trade(0, 1, 5)], [fill(0, "open", 1), fill(1, "close", -1), fill(0, "open", 1), fill(1, "close", -1)]),
        ([trade(0, 2, 5)], [fill(0, "open", 1), fill(1, "close", -1)]),
    ],
)
def test_missing_ambiguous_or_unreconciled_evidence_never_reports_a_win(trades, fills):
    out = campaign_report(trades, fills)
    assert out["diagnostics"] and out["metrics"]["campaign_evidence_complete"] == 0
    assert out["metrics"]["net_campaign_win_rate"] is None


def test_completed_campaign_prefix_is_not_changed_by_future_records():
    trades = [trade(0, 1, 5), trade(2, 3, -10)]
    fills = [fill(0, "open", 1), fill(1, "close", -1), fill(2, "open", 1), fill(3, "close", -1)]
    assert campaign_report(trades[:1], fills[:2])["campaigns"][0] == campaign_report(trades, fills)["campaigns"][0]


def test_native_metrics_and_artifact_share_one_complete_position(tmp_path):
    dates = pd.bdate_range("2026-01-01", periods=4)
    data = {"A.US": pd.DataFrame({"open": [100, 100, 120, 60], "close": [100, 100, 120, 60]}, index=dates)}

    class Loader:
        def fetch(self, *args, **kwargs):
            return data

    class Signal:
        def generate(self, frames):
            return {"A.US": pd.Series([0.5, 0.25, 0.8, 0], index=dates)}

    cfg = {
        "codes": ["A.US"],
        "initial_cash": 1000,
        "position_adjustment": "rebalance",
        "us_commission": 0,
        "us_minimum_fee": 0,
        "slippage_us": 0,
        "us_whole_shares": True,
    }
    GlobalEquityEngine(cfg).run_backtest(cfg, Loader(), Signal(), tmp_path)
    metrics = pd.read_csv(tmp_path / "artifacts/metrics.csv").iloc[0]
    report = json.loads((tmp_path / "artifacts/campaigns.json").read_text())
    assert len(report["campaigns"]) == 1 and metrics.closed_campaign_count == 1 and metrics.open_campaign_count == 0
    assert metrics.trade_count > metrics.closed_campaign_count
    assert metrics.net_campaign_closed_pnl == pytest.approx(metrics.net_closed_trade_pnl)
    assert report["metrics"]["net_campaign_win_rate"] == metrics.net_campaign_win_rate
    legacy = calc_metrics(pd.Series([100, 101], index=dates[:2]), [], 100)
    assert legacy["net_campaign_win_rate"] is None


def test_empty_equity_has_no_campaign_evidence():
    result = calc_metrics(pd.Series(dtype=float), [], initial_cash=100)
    assert result["campaign_evidence_complete"] == 0
    assert result["net_campaign_win_rate"] is None
