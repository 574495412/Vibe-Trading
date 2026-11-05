"""Small fractional holdings must not disappear from account valuation."""

from dataclasses import asdict, fields

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy
from research.high_quality_factors.test_mixed_merger import data, run


def split_fixture():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = 1e16
    action = CorporateAction("OLD", "split", days[3], days[2], 1e-14)
    return days, prices, scores, eligible, action


def test_positive_subthreshold_position_retains_all_value_and_independent_audit():
    days, prices, scores, eligible, action = split_fixture()
    result = run(days, prices, scores, eligible, [action], signals=[days[1]])
    quantity = result.positions.at[days[3], "OLD"]
    assert 0 < quantity < 1e-10
    expected = result.daily.at[days[3], "cash"] + quantity * prices.at[days[3], "OLD"]
    assert expected == pytest.approx(result.daily.at[days[2], "nav"])
    assert result.daily.at[days[3], "nav"] == pytest.approx(expected)
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        prices, prices, opening, closing, result.stock_receivables)["arithmetic"] == "pass"
    tampered = result.daily.copy()
    tampered.at[days[3], "nav"] = tampered.at[days[3], "cash"]
    with pytest.raises(ValueError, match="nav"):
        audit_ledger(tampered, result.positions, result.orders, result.events,
                     prices, prices, opening, closing, result.stock_receivables)
    forged = result.positions.copy()
    forged.at[days[3], "OLD"] *= 1.0 + 5e-11
    with pytest.raises(ValueError, match="position"):
        audit_ledger(result.daily, forged, result.orders, result.events,
                     prices, prices, opening, closing, result.stock_receivables)


def test_missing_close_for_positive_subthreshold_position_fails_closed():
    days, prices, scores, eligible, action = split_fixture()
    result = run(days, prices, scores, eligible, [action], signals=[days[1]])
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    prices.at[days[3], "OLD"] = np.nan
    with pytest.raises(ValueError, match="missing close for held position"):
        run(days, prices, scores, eligible, [action], signals=[days[1]])
    with pytest.raises(ValueError, match="held close"):
        audit_ledger(result.daily, result.positions, result.orders, result.events,
                     prices, prices, opening, closing, result.stock_receivables)


@pytest.mark.parametrize("scenario", ["filled", "unfilled", "cancelled"])
def test_microshare_order_with_material_notional_is_not_dropped(scenario):
    days, prices, scores, eligible = data()
    prices.loc[:, "OLD"] = 1e19
    opening_prices = prices.copy()
    actions = []
    if scenario == "filled":
        opening_prices.at[days[2], "OLD"] = 5e18
    elif scenario == "unfilled":
        opening_prices.at[days[2], "OLD"] = np.nan
    else:
        actions = [CorporateAction("OLD", "split", days[2], days[1], 2.)]
    result = run(days, prices, scores, eligible, actions, signals=[days[1]], open_prices=opening_prices)
    order = result.orders[(result.orders.date == days[2]) & (result.orders.id == "OLD")].iloc[0]
    assert order.requested_shares == pytest.approx(1e-13, rel=1e-12, abs=0)
    assert order.requested_shares * prices.at[days[1], "OLD"] == pytest.approx(1_000_000.)
    if scenario == "filled":
        assert order.status == "filled" and order.filled_shares == order.requested_shares
    elif scenario == "unfilled":
        assert order.status == "unfilled" and order.filled_shares == 0
    else:
        assert order.status == "cancelled_event" and order.filled_shares == 0
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        opening_prices, prices, opening, closing, result.stock_receivables)["arithmetic"] == "pass"


@pytest.mark.parametrize("scenario", ["filled", "unfilled", "cancelled"])
def test_strategy_reconstructs_material_microshare_order(scenario):
    idx = pd.date_range("2004-01-01 16:00", "2005-02-04 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"OLD": 1e19 * np.exp(t * .0003), "NEW": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    prices = adjusted.copy()
    opening_prices = prices.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    execution_day = pd.Timestamp("2005-02-01 16:00", tz=idx.tz)
    actions = []
    if scenario == "filled":
        opening_prices.at[execution_day, "OLD"] /= 2
    elif scenario == "unfilled":
        opening_prices.at[execution_day, "OLD"] = np.nan
    else:
        prior = idx[idx.get_loc(execution_day) - 1]
        actions = [CorporateAction("OLD", "split", execution_day, prior, 2.)]
    scores = momentum_252_21(adjusted, eligible=member)
    result = replay_cash_account(opening_prices, prices, scores, member, signals,
                                 corporate_actions=actions, confirmed_complete_corporate_actions=True,
                                 session_open_at=opening, session_close_at=closing)
    row = result.orders[(result.orders.date == execution_day) & (result.orders.id == "OLD")].iloc[0]
    assert row.status == ("cancelled_event" if scenario == "cancelled" else scenario)
    assert 0 < row.requested_shares < 1e-12
    action_rows = pd.DataFrame([asdict(action) for action in actions], columns=[f.name for f in fields(CorporateAction)])
    assert audit_strategy(adjusted, opening_prices, prices, member, known, scores, result.daily,
                          result.positions, result.orders, result.selections, result.events,
                          action_rows, stock_receivables=result.stock_receivables)["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, opening_prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"


def test_audit_rejects_economically_material_stock_claim_deviation():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "stock_merger", days[3], days[2], 0.,
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    result = run(days, prices, scores, eligible, [action], signals=[days[1]])
    corrupted = result.stock_receivables.copy()
    corrupted.at[days[3], "NEW"] *= 1.0 + 5e-11
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    with pytest.raises(ValueError, match="stock receivable quantity"):
        audit_ledger(result.daily, result.positions, result.orders, result.events,
                     prices, prices, opening, closing, corrupted)
    forged_events = result.events.copy()
    mask = forged_events.kind == "stock_merger"
    forged_events.loc[mask, "stock_receivable_delta"] *= 1.0 + 5e-11
    with pytest.raises(ValueError, match="stock claim"):
        audit_ledger(result.daily, result.positions, result.orders, forged_events,
                     prices, prices, opening, closing, result.stock_receivables)


def test_audit_rejects_material_event_share_metadata_deviation():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = 1e16
    action = CorporateAction("OLD", "split", days[3], days[2], 2.)
    result = run(days, prices, scores, eligible, [action], signals=[days[1]])
    forged_events = result.events.copy()
    mask = forged_events.kind == "split"
    forged_events.loc[mask, "shares_before"] *= 1.0 + 5e-11
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    with pytest.raises(ValueError, match="event shares before"):
        audit_ledger(result.daily, result.positions, result.orders, forged_events,
                     prices, prices, opening, closing, result.stock_receivables)


@pytest.mark.parametrize("ratio", [0.5, 1.0 - 5e-11])
def test_both_auditors_reject_low_price_forgery_with_material_notional(ratio):
    idx = pd.date_range("2004-01-01 16:00", "2005-02-04 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"OLD": 2e-8 * np.exp(t * .0003), "NEW": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    execution_day = pd.Timestamp("2005-02-01 16:00", tz=idx.tz)
    true_opens = adjusted.copy()
    true_opens.at[execution_day, "OLD"] /= 2
    false_opens = true_opens.copy()
    false_opens.at[execution_day, "OLD"] *= ratio
    result = replay_cash_account(false_opens, adjusted, scores, member, signals,
                                 confirmed_no_corporate_actions_or_delistings=True)
    order = result.orders[(result.orders.date == execution_day) & (result.orders.id == "OLD")].iloc[0]
    assert order.status == "filled"
    assert abs(order.price - true_opens.at[execution_day, "OLD"]) * abs(order.filled_shares) > 1e-6
    with pytest.raises(ValueError, match="fill versus open"):
        audit_ledger(result.daily, result.positions, result.orders, result.events,
                     true_opens, adjusted, opening, closing, result.stock_receivables)
    actions = pd.DataFrame(columns=[f.name for f in fields(CorporateAction)])
    forged_orders = result.orders.copy()
    mask = (forged_orders.date == execution_day) & (forged_orders.id == "OLD")
    forged_orders.loc[mask, "fee"] = abs(order.filled_shares) * true_opens.at[execution_day, "OLD"] * .001
    with pytest.raises(ValueError, match="execution price"):
        audit_strategy(adjusted, true_opens, adjusted, member, known, scores, result.daily,
                       result.positions, forged_orders, result.selections, result.events,
                       actions, stock_receivables=result.stock_receivables)
