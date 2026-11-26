"""Native day-order integration: timing, costs, cash, identity and default parity."""
from dataclasses import asdict

import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine


def fixture(**changes):
    all_dates = pd.bdate_range("2021-02-26", periods=9)
    frame = pd.DataFrame(dict(open=100., high=110., low=95., close=100., volume=100000), index=all_dates)
    config = dict(initial_cash=5000., us_cash_account=True, us_whole_shares=True,
                  us_cash_day_orders=True, position_adjustment="hold", interval="1D", leverage=1,
                  slippage_us=0., us_settlement_dates=list(pd.bdate_range("2021-02-01", "2021-05-01").strftime("%Y-%m-%d")))
    config.update(changes)
    return all_dates[1:], {"A.US": frame}, config


def buy(quantity=10, price=100.):
    return dict(id="entry", kind="buy_limit", symbol="A.US", quantity=quantity, price=price, metadata={"anchor": price})


def sell(position, day, kind="sell_stop", price=90.):
    order = dict(id=kind+str(day.date()), kind=kind, symbol="A.US", quantity=int(position["size"]), campaign_id=position["campaign"]["id"])
    if kind == "sell_stop": order["price"] = price
    return order


def run(planner, frames=None, **changes):
    dates, original, config = fixture(**changes)
    frames = original if frames is None else frames
    engine = GlobalEquityEngine(config)
    codes = sorted(frames)
    engine.configure_cash_day_orders(planner, dates, frames, codes)
    closes = pd.DataFrame({s: f.close for s, f in frames.items()}).reindex(dates)
    targets = pd.DataFrame(1., index=dates, columns=codes)  # must never create normal target orders
    engine._execute_bars(dates, frames, closes, targets, codes)
    return engine


def one_entry(bars, state, timestamp):
    return [buy()] if state["bootstrap"] else []


def test_limit_touch_price_ceiling_and_exact_native_effective_cash_cost():
    engine = run(one_entry, slippage_us=.001, us_commission=.003, us_minimum_fee=1.)
    fill = engine.fill_records[0]
    assert fill.timestamp == pd.Timestamp("2021-03-01")
    assert fill.signed_quantity == 10 and fill.execution_price == 100.
    assert fill.fee == pytest.approx(10 * 100.1 * .003 + 10 * .1)
    assert engine._cash_journal[0]["capital_including_claims"] == pytest.approx(5000 - 10 * 100.1 - 10 * 100.1 * .003)
    record = next(r for r in engine._day_journal if r["event"] == "resolve")
    assert record["raw_fill_price"] == 100 and record["cost_reference_price"] == pytest.approx(100.1)


def test_gap_improvement_and_untouched_day_order_expiry():
    dates, frames, _ = fixture()
    frames["A.US"].loc[dates[0], ["open", "low"]] = [90., 85.]
    engine = run(one_entry, frames)
    assert engine.fill_records[0].execution_price == 90.
    frames["A.US"].loc[dates[0], ["open", "low", "close"]] = [108., 101., 105.]
    engine = run(one_entry, frames)
    assert not engine.fill_records  # next day's touch cannot resurrect an expired order
    assert any(r.get("status") == "expire_untouched" for r in engine._day_journal)


def test_stop_gap_and_sale_proceeds_stay_unspendable_until_native_settlement():
    dates, frames, _ = fixture()
    frames["A.US"].loc[dates[1], ["open", "low", "close"]] = [80., 75., 80.]
    def planner(bars, state, day):
        if state["bootstrap"]: return [buy()]
        return [sell(p, day, price=90.) for p in state["positions"].values()]
    engine = run(planner, frames)
    exits = [f for f in engine.fill_records if f.action == "close"]
    assert len(exits) == 1 and exits[0].execution_price == 80. and exits[0].timestamp == dates[1]
    assert engine._cash_journal[1]["available_cash"] == 4000.
    assert engine._cash_journal[1]["capital_including_claims"] == 4800.
    assert engine._cash_journal[3]["available_cash"] == 4000.  # settlement date is still locked
    assert engine._cash_journal[4]["available_cash"] == 4800.


def test_fourth_bar_close_preplanned_at_third_close_and_stop_oco():
    dates, frames, _ = fixture()
    def planner(bars, state, day):
        if state["bootstrap"]: return [buy()]
        orders = []
        for p in state["positions"].values():
            orders.append(sell(p, day))
            if p["held_bars"] == 3: orders.append(sell(p, day, "sell_close"))
        return orders
    engine = run(planner, frames)
    exits = [f for f in engine.fill_records if f.action == "close"]
    assert len(exits) == 1 and exits[0].timestamp == dates[3] and exits[0].reason == "cash_day_sell_close"
    frames["A.US"].loc[dates[3], "low"] = 80.
    engine = run(planner, frames)
    exits = [f for f in engine.fill_records if f.action == "close"]
    assert len(exits) == 1 and exits[0].reason == "cash_day_sell_stop"
    assert any(r.get("status") == "cancel_campaign_changed" for r in engine._day_journal)


def test_full_native_cash_fitting_and_fees_never_overdraft():
    def planner(bars, state, day): return [buy(100)] if state["bootstrap"] else []
    engine = run(planner, initial_cash=1000., slippage_us=.001, us_commission=.003)
    assert engine.fill_records[0].signed_quantity == 9
    assert min(r["available_cash"] for r in engine._cash_journal) >= 0


def test_missing_held_quote_and_action_units_fail_instead_of_stale_fills():
    dates, frames, _ = fixture()
    def planner(bars, state, day):
        if state["bootstrap"]: return [buy()]
        return [sell(p, day) for p in state["positions"].values()]
    missing = {s: f.drop(dates[1]) for s, f in frames.items()}
    with pytest.raises(ValueError, match="UNKNOWN_DAY_ORDER_QUOTE|MISSING_HELD_SECURITY_BAR"): run(planner, missing)
    with pytest.raises(ValueError, match="UNKNOWN_DAY_ORDER_ACTION_UNITS"):
        run(planner, us_corporate_actions=[dict(symbol="A.US", kind="split", date=str(dates[1].date()), ratio=2., source="fixture")])
    cancelled = run(one_entry, us_corporate_actions=[dict(symbol="A.US", kind="split", date=str(dates[0].date()), ratio=2., source="fixture")])
    assert not cancelled.fill_records


def test_future_mutation_cannot_change_prior_fills_or_plans_and_snapshot_is_detached():
    dates, frames, _ = fixture()
    def planner(bars, state, day):
        bars["A.US"]["close"] = -1
        if state["bootstrap"]: return [buy()]
        positions = state["positions"]
        requests = [sell(p, day, "sell_open") for p in positions.values()]
        for p in positions.values(): p["size"] = 9999
        return requests
    original = run(planner, frames)
    changed = {s: f.copy() for s, f in frames.items()}
    changed["A.US"].loc[dates[4]:, ["open", "high", "low", "close"]] *= 7
    later = run(planner, changed)
    assert [asdict(f) for f in original.fill_records if f.timestamp < dates[4]] == [asdict(f) for f in later.fill_records if f.timestamp < dates[4]]
    assert (frames["A.US"].close > 0).all()


def test_default_off_preserves_native_fills_cash_and_equity():
    dates, frames, config = fixture()
    config.pop("us_cash_day_orders")
    def plain(config):
        engine = GlobalEquityEngine(config)
        closes = pd.DataFrame({"A.US": frames["A.US"].close}).reindex(dates)
        engine._execute_bars(dates, frames, closes, pd.DataFrame({"A.US": .5}, index=dates), ["A.US"])
        return engine
    before, after = plain(config), plain({**config, "us_cash_day_orders": False})
    assert [asdict(f) for f in before.fill_records] == [asdict(f) for f in after.fill_records]
    assert before._cash_journal == after._cash_journal and before.equity_snapshots == after.equity_snapshots
    assert not before._day_journal and not after._day_journal


@pytest.mark.parametrize("change", [dict(us_cash_day_orders=1), dict(us_cash_account=False), dict(us_whole_shares=False),
    dict(leverage=2), dict(interval="1h"), dict(position_adjustment="rebalance")])
def test_unsupported_configs_rejected(change):
    _, _, config = fixture(**change)
    with pytest.raises(ValueError): GlobalEquityEngine(config)


@pytest.mark.parametrize("change", [dict(quantity=True), dict(quantity=1.5), dict(price=0), dict(price=float("nan")), dict(id=""), dict(kind="sell_short")])
def test_invalid_order_contracts_rejected(change):
    def planner(bars, state, day): return [{**buy(), **change}] if state["bootstrap"] else []
    with pytest.raises(ValueError): run(planner)
