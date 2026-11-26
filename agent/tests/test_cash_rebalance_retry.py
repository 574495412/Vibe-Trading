"""Native cash retry clocks, bounded intents and unchanged default execution."""

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


def case(**overrides):
    dates = pd.bdate_range("2021-03-01", periods=14)
    config = {"initial_cash": 1000, "us_cash_account": True, "us_whole_shares": True,
        "position_adjustment": "rebalance", "interval": "1D", "slippage_us": 0,
        "rebalance_mask": [str(dates[0].date()), str(dates[1].date())],
        "us_settlement_dates": [str(d.date()) for d in pd.bdate_range("2021-02-01", "2021-05-01")],
        "cash_rebalance_retry_sessions": 5}
    config.update(overrides)
    frames = {s: pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0,
        "close": 100.0, "volume": 100000.0}, index=dates) for s in ["A.US", "B.US"]}
    targets = pd.DataFrame({"A.US": [1.0] + [0.0] * 13, "B.US": [0.0] + [1.0] * 13}, index=dates)
    return dates, config, frames, targets


def run(dates, config, frames, targets):
    engine = GlobalEquityEngine(config)
    engine._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}), targets, list(frames))
    return engine


def buys(engine, symbol="B.US"):
    return [f for f in engine.fill_records if f.symbol == symbol and f.signed_quantity > 0]


def test_retry_waits_until_after_observed_settlement_and_preserves_original_quantity():
    dates, cfg, frames, targets = case()
    e = run(dates, cfg, frames, targets)
    # Mar2 sale, T+2 Mar4 close, spendable Mar5 open under this account contract.
    assert [(f.timestamp, f.signed_quantity) for f in buys(e)] == [(dates[4], 10)]
    assert all(r["available_cash"] >= -1e-8 for r in e._cash_journal)
    enqueue = [r for r in e._cash_retry_journal if r["event"] == "enqueue"]
    assert len(enqueue) == 1 and enqueue[0]["initial_unfilled"] == 10
    assert enqueue[0]["born_bar"] == 1 and enqueue[0]["expires_bar"] == 6
    assert any(r.get("reason") == "completed" for r in e._cash_retry_journal)


def test_off_is_legacy_monthly_mask_and_not_an_implicit_daily_rebalance():
    dates, cfg, frames, targets = case(cash_rebalance_retry_sessions=0)
    e = run(dates, cfg, frames, targets)
    assert not buys(e) and not e._cash_retry_journal
    assert e.rebalance_bars_executed == 2


def test_expiration_and_new_target_cancel_old_buy_intent():
    dates, cfg, frames, targets = case(cash_rebalance_retry_sessions=2)
    expired = run(dates, cfg, frames, targets)
    assert not buys(expired)
    assert any(r.get("reason") == "expired" for r in expired._cash_retry_journal)
    cfg["cash_rebalance_retry_sessions"] = 5
    cfg["rebalance_mask"].append(str(dates[3].date()))
    targets.loc[dates[3]:, "B.US"] = 0
    replaced = run(dates, cfg, frames, targets)
    assert not buys(replaced)
    assert any(r.get("reason") == "new_scheduled_target" for r in replaced._cash_retry_journal)


def test_retry_reprices_open_but_does_not_refill_price_drift_or_exceed_queued_shares():
    dates, cfg, frames, targets = case()
    frames["B.US"].loc[dates[4]:, ["open", "close"]] = 50
    e = run(dates, cfg, frames, targets)
    assert sum(f.signed_quantity for f in buys(e)) == 10  # never the20shares a new target could request
    assert len(buys(e)) == 1
    assert e.capital == 1000  # terminal sale at unchanged50


def test_retry_fees_and_price_gap_cannot_spend_locked_cash_or_exceed_target_budget():
    dates, cfg, frames, targets = case(us_commission=0.01, us_minimum_fee=1)
    frames["B.US"].loc[dates[4]:, ["open", "close"]] = 140
    e = run(dates, cfg, frames, targets)
    assert buys(e)
    assert sum(f.signed_quantity for f in buys(e)) <= 7
    for attempt in (r for r in e._cash_retry_journal if r["event"] == "attempt"):
        assert sum(f["price"] * f["quantity"] + f["fee"] for f in attempt["filled"]) <= attempt["available_before"] + 1e-8
        assert sum(f["price"] * f["quantity"] for f in attempt["filled"]) <= attempt["buy_notional_room"] + 1e-8


def test_unknown_dividend_and_initial_fee_shortfall_do_not_create_retry_intents():
    dates, cfg, frames, targets = case(us_commission=0.01, us_minimum_fee=1,
        us_corporate_actions=[{"symbol": "A.US", "date": "2021-03-02", "kind": "dividend", "amount": 10, "source": "fixture"}])
    cfg["rebalance_mask"] = [str(dates[0].date())]
    targets.loc[:, "A.US"] = 1
    targets.loc[:, "B.US"] = 0
    e = run(dates, cfg, frames, targets)
    assert not e._cash_retry_journal
    assert e.available_cash(dates[5]) < e.capital


def test_pre_action_intent_is_cancelled_and_unknown_held_event_still_fails():
    dates, cfg, frames, targets = case(us_corporate_actions=[
        {"symbol": "B.US", "date": "2021-03-04", "kind": "split", "ratio": 2, "source": "fixture"}])
    e = run(dates, cfg, frames, targets)
    assert not buys(e)
    assert any(r.get("reason") == "corporate_action" for r in e._cash_retry_journal)
    cfg["us_corporate_actions"] = [{"symbol": "A.US", "date": "2021-03-02", "kind": "unsupported", "source": "fixture"}]
    with pytest.raises(ValueError, match="UNRESOLVED_MATERIAL_ACTION"):
        run(dates, cfg, frames, targets)


def test_capacity_guard_still_binds_retry_fills():
    dates, cfg, frames, targets = case(equity_max_previous_volume_fraction=0.001)
    for symbol, frame in frames.items():
        previous = frame.iloc[:1].copy()
        previous.index = [dates[0] - pd.offsets.BDay()]
        frames[symbol] = pd.concat([previous, frame])
    frames["B.US"].loc[dates[3], "volume"] = 100
    with pytest.raises(ValueError, match="UNKNOWN_CAPACITY_LIMIT"):
        run(dates, cfg, frames, targets)


def test_future_closes_and_prices_do_not_change_prior_retry_fills():
    dates, cfg, frames, targets = case()
    original = run(dates, cfg, frames, targets)
    for frame in frames.values():
        frame.loc[dates[7]:, ["open", "close"]] *= 5
    changed = run(dates, cfg, frames, targets)
    def before(e):
        return [(f.symbol, f.timestamp, f.signed_quantity, f.execution_price, f.fee)
                for f in e.fill_records if f.timestamp < dates[7]]
    assert before(original) == before(changed)


@pytest.mark.parametrize("value", [True, -1, 21, 1.5, "5", None])
def test_invalid_retry_contract_rejected(value):
    _, cfg, _, _ = case(cash_rebalance_retry_sessions=value)
    with pytest.raises(ValueError):
        GlobalEquityEngine(cfg)


def test_terminal_cancels_pending_without_a_same_day_retry():
    dates, cfg, frames, targets = case()
    dates = dates[:5]
    e = run(dates, cfg, {s: f.loc[dates] for s, f in frames.items()}, targets.loc[dates])
    assert not buys(e)
    assert any(r.get("reason") == "terminal" for r in e._cash_retry_journal)


def test_hk_board_lots_and_partial_capacity_are_native_retry_constraints():
    dates, cfg, frames, targets = case()
    cfg.pop("us_cash_account")
    cfg.pop("us_whole_shares")
    calendar = cfg.pop("us_settlement_dates")
    cfg.update(hk_cash_account=True, hk_require_explicit_lots=True, hk_settlement_dates=calendar,
               hk_lot_sizes={"A.HK": 5, "B.HK": 5}, hk_all_in_fee_bps=0, slippage_hk=0,
               equity_max_previous_volume_fraction=0.001, hk_capacity_execution="partial")
    frames = {s.replace(".US", ".HK"): f.copy() for s, f in frames.items()}
    targets = targets.rename(columns=lambda s: s.replace(".US", ".HK"))
    for symbol, frame in frames.items():
        previous = frame.iloc[:1].copy()
        previous.index = [dates[0] - pd.offsets.BDay()]
        frames[symbol] = pd.concat([previous, frame])
    frames["B.HK"].loc[dates[3], "volume"] = 5000  # only one5sharelot onfirstretry
    e = GlobalEquityEngine(cfg, market="hk")
    e._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}), targets, list(frames))
    assert [(f.timestamp, f.signed_quantity) for f in buys(e, "B.HK")] == [(dates[4], 5), (dates[5], 5)]
    assert all(f.signed_quantity % 5 == 0 for f in buys(e, "B.HK"))


def test_post_may2024_tplus1_release_uses_the_same_after_close_clock():
    _, cfg, frames, targets = case()
    dates = pd.bdate_range("2024-06-03", periods=14)
    for frame in frames.values():
        frame.index = dates
    targets.index = dates
    cfg["rebalance_mask"] = [str(dates[0].date()), str(dates[1].date())]
    cfg["us_settlement_dates"] = [str(d.date()) for d in pd.bdate_range("2024-05-01", "2024-08-01")]
    e = run(dates, cfg, frames, targets)
    assert [(f.timestamp, f.signed_quantity) for f in buys(e)] == [(dates[3], 10)]


def test_retry_cannot_use_its_current_session_close_for_open_sizing():
    dates, cfg, frames, targets = case()
    frames["B.US"].loc[dates[4], "close"] = 1000
    e = run(dates, cfg, frames, targets)
    assert [(f.timestamp, f.signed_quantity, f.execution_price) for f in buys(e)] == [(dates[4], 10, 100)]


def test_stop_cancels_pending_before_any_retry_commit():
    dates, cfg, frames, targets = case()

    class StoppedEngine(GlobalEquityEngine):
        def before_rebalance_bar(self, timestamp, data_map, codes):
            super().before_rebalance_bar(timestamp, data_map, codes)
            return timestamp == dates[4]

    e = StoppedEngine(cfg)
    e._execute_bars(dates, frames, pd.DataFrame({s: f.close for s, f in frames.items()}), targets, list(frames))
    assert not buys(e)
    assert any(r.get("reason") == "stopped" for r in e._cash_retry_journal)
