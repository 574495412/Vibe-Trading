"""Hand-calculated zero-fee hypothetical checks on invented account paths."""
import pandas as pd
import numpy as np
import pytest
from dataclasses import asdict

from research.high_quality_factors.cash_replay import (
    CorporateAction, Replay, ZeroFeeReplay, replay_cash_account, replay_zero_fee_counterfactual,
)
from research.high_quality_factors.ledger_audit import audit_ledger, audit_zero_fee_ledger
from research.high_quality_factors.research_runner import _frame_hash, _json_hash
from research.high_quality_factors.strategy_audit import audit_orders_from_scores, audit_zero_fee_orders_from_scores
from research.high_quality_factors.test_mixed_merger import data, run


def _empty_actions():
    return pd.DataFrame(columns=["effective_date", "id", "kind", "value", "known_at", "pay_date",
                                 "pay_available_at", "currency"])


def _order_audit(account, raw_open, raw_close, membership, known, scores, *, zero):
    function = audit_zero_fee_orders_from_scores if zero else audit_orders_from_scores
    return function(raw_open, raw_close, membership, known, scores, account.daily, account.positions,
                    account.orders, account.selections, account.events, _empty_actions(),
                    stock_receivables=account.stock_receivables)


def test_frozen_net_fixture_retains_all_prechange_normalized_hashes():
    idx, prices, scores, eligible = data()
    result = run(idx, prices, scores, eligible, [])
    expected = {"daily": "43885d2596936acb51e277944600b263a5809821358743f44e449a05e65cae5b",
                "positions": "d91e68cccffd4483af32ed21e18bbad3907f880dd0bdcbe775e5eb24fbac0eed",
                "orders": "85b88541266df4d7447fd385102abd16a2e81acd12eccb0818193d6bafa12016",
                "events": "d482d9867c1e3bd15da4a2f65c54cbae001d735985512d1771420be5bfd41a5f",
                "stock_receivables": "b9fad2c0729e30f4a52926c328aa4cd593b432ba3af73277df450dcf21678600"}
    assert type(result) is Replay
    assert {name: _frame_hash(getattr(result, name)) for name in expected} == expected
    rows = [{"date": pd.Timestamp(day).isoformat(), "ids": list(ids) if ids is not None else None}
            for day, ids in sorted(result.selections.items())]
    assert _json_hash(rows) == "471c8f55045db147d0f03746bdee79de6d569cb53e884bb82f13f6e1ce3f9a44"


def test_overnight_gap_creates_different_zero_fee_positions_and_nav():
    idx = pd.DatetimeIndex(["2023-01-30 16:00", "2023-01-31 16:00", "2023-02-01 16:00", "2023-02-02 16:00"],
                           tz="America/New_York")
    close = pd.DataFrame({"A": [100., 100., 121., 121.], "B": [100.] * 4}, index=idx)
    opening = close.copy()
    opening.at[idx[2], "A"] = 110.
    membership = pd.DataFrame(True, index=idx, columns=close.columns, dtype="boolean")
    known = pd.DataFrame({name: idx for name in close.columns}, index=idx)
    scores = pd.DataFrame(np.nan, index=idx, columns=close.columns)
    scores.loc[idx[1]] = [2., 1.]
    args = (opening, close, scores, membership, [idx[1]])
    options = {"confirmed_no_corporate_actions_or_delistings": True}
    net = replay_cash_account(*args, **options)
    zero = replay_zero_fee_counterfactual(*args, **options)
    assert type(net) is Replay and isinstance(zero, ZeroFeeReplay)
    assert zero.cost_scenario == "zero_fee_counterfactual"
    with pytest.raises(AttributeError):
        zero.cost_scenario = "net"
    assert net.positions.at[idx[2], "A"] == pytest.approx(1_000_000 / (110 * 1.001))
    assert zero.positions.at[idx[2], "A"] == pytest.approx(1_000_000 / 110)
    assert net.daily.at[idx[2], "nav"] == pytest.approx(1_098_901.0989010988)
    assert zero.daily.at[idx[2], "nav"] == pytest.approx(1_100_000.)
    assert zero.daily.fees.eq(0).all() and zero.orders.fee.eq(0).all()
    assert zero.daily.at[idx[2], "nav"] != pytest.approx(net.daily.at[idx[2], "nav"] + net.daily.at[idx[2], "fees"])
    assert audit_ledger(net.daily, net.positions, net.orders, net.events, opening, close)["arithmetic"] == "pass"
    assert audit_zero_fee_ledger(zero.daily, zero.positions, zero.orders, zero.events, opening, close)["cost_scenario"] == "zero_fee_counterfactual"
    assert _order_audit(net, opening, close, membership, known, scores, zero=False)["order_conformance_given_scores"] == "pass"
    assert _order_audit(zero, opening, close, membership, known, scores, zero=True)["cost_scenario"] == "zero_fee_counterfactual"
    with pytest.raises(ValueError):
        audit_ledger(zero.daily, zero.positions, zero.orders, zero.events, opening, close)
    with pytest.raises(ValueError):
        audit_zero_fee_ledger(net.daily, net.positions, net.orders, net.events, opening, close)
    with pytest.raises(ValueError):
        _order_audit(zero, opening, close, membership, known, scores, zero=False)
    with pytest.raises(ValueError):
        _order_audit(net, opening, close, membership, known, scores, zero=True)
    forged = zero.orders.copy()
    forged.loc[0, "fee"] = 1e-12
    with pytest.raises(ValueError, match="exactly zero"):
        audit_zero_fee_ledger(zero.daily, zero.positions, forged, zero.events, opening, close)
    with pytest.raises(ValueError, match="order fee"):
        audit_zero_fee_orders_from_scores(opening, close, membership, known, scores,
                                          zero.daily, zero.positions, forged, zero.selections, zero.events,
                                          _empty_actions(), stock_receivables=zero.stock_receivables)
    forged_daily = zero.daily.copy()
    forged_daily.loc[idx[2], "fees"] = 1e-12
    with pytest.raises(ValueError, match="exactly zero daily fees"):
        audit_zero_fee_ledger(forged_daily, zero.positions, zero.orders, zero.events, opening, close)


def test_halted_sale_preserves_old_holdings_in_both_scenarios():
    idx = pd.DatetimeIndex(["2023-01-30 16:00", "2023-01-31 16:00", "2023-02-01 16:00",
                            "2023-02-27 16:00", "2023-02-28 16:00", "2023-03-01 16:00"],
                           tz="America/New_York")
    close = pd.DataFrame({"A": [100., 100., 100., 100., 100., 90.], "B": [100.] * 6}, index=idx)
    opening = close.copy()
    opening.at[idx[-1], "A"] = np.nan
    membership = pd.DataFrame(True, index=idx, columns=close.columns, dtype="boolean")
    known = pd.DataFrame({name: idx for name in close.columns}, index=idx)
    scores = pd.DataFrame(np.nan, index=idx, columns=close.columns)
    scores.loc[idx[1]] = [2., 1.]
    scores.loc[idx[4]] = [1., 2.]
    args = (opening, close, scores, membership, [idx[1], idx[4]])
    options = {"confirmed_no_corporate_actions_or_delistings": True}
    net = replay_cash_account(*args, **options)
    zero = replay_zero_fee_counterfactual(*args, **options)
    assert net.positions.at[idx[-1], "A"] == pytest.approx(1_000_000 / (100 * 1.001))
    assert zero.positions.at[idx[-1], "A"] == pytest.approx(10_000.)
    assert net.daily.at[idx[-1], "nav"] == pytest.approx(899_100.8991008991)
    assert zero.daily.at[idx[-1], "nav"] == pytest.approx(900_000.)
    for result, zero_flag in ((net, False), (zero, True)):
        orders = result.orders[result.orders.date == idx[-1]].set_index("id")
        assert orders.loc["A", "status"] == "unfilled" and orders.loc["A", "filled_shares"] == 0
        assert orders.loc["B", "status"] == "unfilled" and orders.loc["B", "filled_shares"] == 0
        assert _order_audit(result, opening, close, membership, known, scores, zero=zero_flag)["order_conformance_given_scores"] == "pass"


def test_no_trade_scenarios_have_equal_values_but_different_labels():
    idx = pd.DatetimeIndex(["2023-01-30 16:00", "2023-01-31 16:00", "2023-02-01 16:00"], tz="America/New_York")
    prices = pd.DataFrame(100., index=idx, columns=["A", "B"])
    scores = pd.DataFrame(np.nan, index=idx, columns=prices.columns)
    membership = pd.DataFrame(True, index=idx, columns=prices.columns, dtype="boolean")
    kwargs = {"confirmed_no_corporate_actions_or_delistings": True}
    net = replay_cash_account(prices, prices, scores, membership, [idx[1]], **kwargs)
    zero = replay_zero_fee_counterfactual(prices, prices, scores, membership, [idx[1]], **kwargs)
    pd.testing.assert_frame_equal(net.daily, zero.daily)
    assert net.orders.empty and zero.orders.empty
    assert type(net) is Replay and zero.cost_scenario == "zero_fee_counterfactual"


def test_small_nonzero_zero_fee_fill_is_never_audited_as_10bp():
    idx = pd.DatetimeIndex(["2023-01-30 16:00", "2023-01-31 16:00", "2023-02-01 16:00"], tz="America/New_York")
    close = pd.DataFrame({"A": [1e12, 1e12, 100.], "B": [100., 100., 100.]}, index=idx)
    opening = close.copy()
    member = pd.DataFrame(True, index=idx, columns=close.columns, dtype="boolean")
    known = pd.DataFrame({name: idx for name in close.columns}, index=idx)
    scores = pd.DataFrame(np.nan, index=idx, columns=close.columns)
    scores.loc[idx[1]] = [2., 1.]
    zero = replay_zero_fee_counterfactual(opening, close, scores, member, [idx[1]],
                                           confirmed_no_corporate_actions_or_delistings=True)
    order = zero.orders.iloc[0]
    assert order.filled_shares == pytest.approx(1e-6) and order.price == 100. and order.fee == 0.
    assert audit_zero_fee_ledger(zero.daily, zero.positions, zero.orders, zero.events, opening, close)["arithmetic"] == "pass"
    assert _order_audit(zero, opening, close, member, known, scores, zero=True)["order_conformance_given_scores"] == "pass"
    with pytest.raises(ValueError, match="positive fee"):
        audit_ledger(zero.daily, zero.positions, zero.orders, zero.events, opening, close)
    with pytest.raises(ValueError, match="positive 10bp order fee"):
        _order_audit(zero, opening, close, member, known, scores, zero=False)
    # Merely making the fee positive must not make an almost-zero fee look
    # like the frozen rate. Absolute currency tolerances used to admit it.
    forged_orders = zero.orders.copy()
    forged_orders.loc[0, "fee"] = 1e-50
    forged_daily = zero.daily.copy()
    forged_daily.loc[idx[2], "fees"] = 1e-50
    with pytest.raises(ValueError, match="order fee"):
        audit_ledger(forged_daily, zero.positions, forged_orders, zero.events, opening, close)
    with pytest.raises(ValueError, match="order fee"):
        audit_orders_from_scores(opening, close, member, known, scores, forged_daily, zero.positions,
                                 forged_orders, zero.selections, zero.events, _empty_actions(),
                                 stock_receivables=zero.stock_receivables)
    # An actual one-ULP rounding difference remains within relative tolerance.
    net = replay_cash_account(opening, close, scores, member, [idx[1]],
                              confirmed_no_corporate_actions_or_delistings=True)
    rounded_orders = net.orders.copy()
    rounded_fee = np.nextafter(rounded_orders.loc[0, "fee"], np.inf)
    rounded_orders.loc[0, "fee"] = rounded_fee
    rounded_daily = net.daily.copy()
    rounded_daily.loc[idx[2], "fees"] = rounded_fee
    assert audit_ledger(rounded_daily, net.positions, rounded_orders, net.events, opening, close)["arithmetic"] == "pass"
    assert audit_orders_from_scores(opening, close, member, known, scores, rounded_daily, net.positions,
                                    rounded_orders, net.selections, net.events, _empty_actions(),
                                    stock_receivables=net.stock_receivables)["order_conformance_given_scores"] == "pass"


def test_dividend_entitlements_are_independently_derived_from_each_scenario():
    idx = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-02", "2023-02-03", "2023-02-06"],
                           tz="America/New_York")
    prices = pd.DataFrame(100., index=idx, columns=["A", "B"])
    member = pd.DataFrame(True, index=idx, columns=prices.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in prices.columns}, index=idx)
    scores = pd.DataFrame(np.nan, index=idx, columns=prices.columns)
    scores.loc[idx[1]] = [2., 1.]
    opens = pd.Series(idx + pd.Timedelta(hours=9, minutes=30), index=idx)
    closes = pd.Series(idx + pd.Timedelta(hours=16), index=idx)
    action = CorporateAction("A", "cash_dividend", idx[3], idx[2] + pd.Timedelta(hours=16), 1., idx[5],
                             pay_available_at=idx[5] + pd.Timedelta(hours=10))
    options = {"corporate_actions": [action], "confirmed_complete_corporate_actions": True,
               "session_open_at": opens, "session_close_at": closes}
    net = replay_cash_account(prices, prices, scores, member, [idx[1]], **options)
    zero = replay_zero_fee_counterfactual(prices, prices, scores, member, [idx[1]], **options)
    assert net.daily.at[idx[3], "receivables"] == pytest.approx(1_000_000 / (100 * 1.001))
    assert zero.daily.at[idx[3], "receivables"] == pytest.approx(10_000.)
    assert net.daily.at[idx[5], "receivables"] == zero.daily.at[idx[5], "receivables"] == 0
    table = pd.DataFrame([asdict(action)])
    for account, audit_ledger_fn, audit_order_fn in (
        (net, audit_ledger, audit_orders_from_scores),
        (zero, audit_zero_fee_ledger, audit_zero_fee_orders_from_scores),
    ):
        assert audit_ledger_fn(account.daily, account.positions, account.orders, account.events,
                               prices, prices, opens, closes, account.stock_receivables)["arithmetic"] == "pass"
        assert audit_order_fn(prices, prices, member, known, scores, account.daily, account.positions,
                              account.orders, account.selections, account.events, table,
                              stock_receivables=account.stock_receivables)["order_conformance_given_scores"] == "pass"


def test_split_at_rebalance_cancels_sell_independently_in_both_accounts():
    days, prices, _, membership = data()
    prices.loc[days[5]:, "OLD"] = 50.
    known = pd.DataFrame({name: days - pd.Timedelta(minutes=1) for name in prices.columns}, index=days)
    scores = pd.DataFrame(np.nan, index=days, columns=prices.columns)
    scores.loc[days[1]] = [3., 2., 1.]
    scores.loc[days[4]] = [1., 3., 2.]
    opens = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closes = pd.Series(days + pd.Timedelta(hours=16), index=days)
    action = CorporateAction("OLD", "split", days[5], days[4], 2.)
    options = {"corporate_actions": [action], "confirmed_complete_corporate_actions": True,
               "session_open_at": opens, "session_close_at": closes}
    net = replay_cash_account(prices, prices, scores, membership, [days[1], days[4]], **options)
    zero = replay_zero_fee_counterfactual(prices, prices, scores, membership, [days[1], days[4]], **options)
    table = pd.DataFrame([asdict(action)])
    for account, ledger_fn, order_fn in (
        (net, audit_ledger, audit_orders_from_scores),
        (zero, audit_zero_fee_ledger, audit_zero_fee_orders_from_scores),
    ):
        sale = account.orders[(account.orders.date == days[5]) & (account.orders.id == "OLD")].iloc[0]
        assert sale.status == "cancelled_event" and sale.filled_shares == 0
        assert account.positions.at[days[5], "OLD"] == pytest.approx(2 * account.positions.at[days[4], "OLD"])
        assert ledger_fn(account.daily, account.positions, account.orders, account.events,
                         prices, prices, opens, closes, account.stock_receivables)["arithmetic"] == "pass"
        assert order_fn(prices, prices, membership, known, scores, account.daily, account.positions,
                        account.orders, account.selections, account.events, table,
                        stock_receivables=account.stock_receivables)["order_conformance_given_scores"] == "pass"


def test_mixed_merger_cancels_orders_and_delivers_scenario_specific_claims():
    days, prices, _, membership = data()
    prices.loc[days[5]:, "OLD"] = np.nan
    membership.loc[days[5]:, "OLD"] = False
    known = pd.DataFrame({name: days - pd.Timedelta(minutes=1) for name in prices.columns}, index=days)
    scores = pd.DataFrame(np.nan, index=days, columns=prices.columns)
    scores.loc[days[1]] = [3., 2., 1.]
    scores.loc[days[4]] = [1., 3., 2.]
    opens = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closes = pd.Series(days + pd.Timedelta(hours=16), index=days)
    action = CorporateAction("OLD", "mixed_merger", days[5], days[4], 40., days[6],
                             pay_available_at=days[6] + pd.Timedelta(hours=10), successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    options = {"corporate_actions": [action], "confirmed_complete_corporate_actions": True,
               "session_open_at": opens, "session_close_at": closes}
    net = replay_cash_account(prices, prices, scores, membership, [days[1], days[4]], **options)
    zero = replay_zero_fee_counterfactual(prices, prices, scores, membership, [days[1], days[4]], **options)
    table = pd.DataFrame([asdict(action)])
    for account, ledger_fn, order_fn in (
        (net, audit_ledger, audit_orders_from_scores),
        (zero, audit_zero_fee_ledger, audit_zero_fee_orders_from_scores),
    ):
        orders = account.orders[account.orders.date == days[5]].set_index("id")
        assert orders.loc["OLD", "status"] == orders.loc["NEW", "status"] == "cancelled_event"
        quantity = account.positions.at[days[4], "OLD"]
        assert account.positions.at[days[5], "OLD"] == 0
        assert account.stock_receivables.at[days[5], "NEW"] == pytest.approx(quantity * .5)
        assert account.daily.at[days[5], "receivables"] == pytest.approx(quantity * 40.)
        assert account.stock_receivables.at[days[6], "NEW"] == 0
        assert account.positions.at[days[6], "NEW"] == pytest.approx(quantity * .5)
        assert account.daily.at[days[6], "receivables"] == 0
        assert ledger_fn(account.daily, account.positions, account.orders, account.events,
                         prices, prices, opens, closes, account.stock_receivables)["arithmetic"] == "pass"
        assert order_fn(prices, prices, membership, known, scores, account.daily, account.positions,
                        account.orders, account.selections, account.events, table,
                        stock_receivables=account.stock_receivables)["order_conformance_given_scores"] == "pass"
    assert zero.positions.at[days[6], "NEW"] > net.positions.at[days[6], "NEW"]
