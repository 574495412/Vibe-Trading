"""Stock-only fixed-ratio merger tests use synthetic prices and dates."""

from dataclasses import asdict, replace

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy
from research.high_quality_factors.test_mixed_merger import data, run


def test_stock_merger_marks_claim_until_delivery_and_audits():
    days, prices, scores, eligible = data()
    prices.loc[days[3]:, "OLD"] = np.nan
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "stock_merger", days[3], days[2], 0.,
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    result = run(days, prices, scores, eligible, [action])
    shares = 1_000_000 / (100 * 1.001)
    assert result.positions.at[days[3], "OLD"] == 0
    assert result.positions.at[days[5], "NEW"] == 0
    assert result.stock_receivables.at[days[5], "NEW"] == pytest.approx(shares * .5)
    assert result.daily.at[days[5], "receivables"] == 0
    assert result.daily.at[days[5], "nav"] == pytest.approx(shares * .5 * 100)
    assert result.stock_receivables.at[days[6], "NEW"] == 0
    assert result.positions.at[days[6], "NEW"] == pytest.approx(shares * .5)
    assert "cash_payment" not in set(result.events.kind)
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        prices, prices, opening, closing, result.stock_receivables)["arithmetic"] == "pass"
    corrupted = result.events.copy()
    corrupted.loc[corrupted.kind == "stock_merger", "stock_receivable_delta"] *= 1.01
    with pytest.raises(ValueError, match="stock claim"):
        audit_ledger(result.daily, result.positions, result.orders, corrupted,
                     prices, prices, opening, closing, result.stock_receivables)


@pytest.mark.parametrize("overrides", [
    {"value": 1.}, {"pay_date": pd.Timestamp("2023-03-02", tz="America/New_York")},
    {"entitlement_policy": "previous_close_no_due_bill"}, {"stock_ratio": 0.},
    {"stock_available_at": None}, {"successor_id": "OLD"},
])
def test_rejects_unsupported_stock_merger_terms(overrides):
    days, prices, scores, eligible = data()
    eligible.loc[days[3]:, "OLD"] = False
    action = CorporateAction("OLD", "stock_merger", days[3], days[2], 0.,
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10))
    with pytest.raises(ValueError):
        run(days, prices, scores, eligible, [replace(action, **overrides)])


@pytest.mark.parametrize("kind", ["stock_merger", "mixed_merger"])
def test_unheld_old_security_does_not_cancel_successor_buy(kind):
    days, prices, scores, eligible = data()
    scores.loc[:, "NEW"] = 4.
    eligible.loc[days[2]:, "OLD"] = False
    prices.loc[days[2]:, "OLD"] = np.nan
    cash_terms = ({"value": 0.} if kind == "stock_merger" else
                  {"value": 40., "pay_date": days[6],
                   "pay_available_at": days[6] + pd.Timedelta(hours=10)})
    action = CorporateAction("OLD", kind, days[2], days[1], successor_id="NEW", stock_ratio=.5,
                             stock_available_at=days[6] + pd.Timedelta(hours=10), **cash_terms)
    result = run(days, prices, scores, eligible, [action], signals=[days[1]])
    order = result.orders[(result.orders.date == days[2]) & (result.orders.id == "NEW")].iloc[0]
    assert order.status == "partial" and order.filled_shares > 0
    assert result.positions.at[days[2], "NEW"] == pytest.approx(1_000_000 / 100.1)
    assert result.stock_receivables.at[days[2], "NEW"] == 0
    opening = pd.Series(days + pd.Timedelta(hours=9, minutes=30), index=days)
    closing = pd.Series(days + pd.Timedelta(hours=16), index=days)
    assert audit_ledger(result.daily, result.positions, result.orders, result.events,
                        prices, prices, opening, closing, result.stock_receivables)["arithmetic"] == "pass"


def test_strategy_audit_reconstructs_stock_merger_and_rejects_changed_terms():
    idx = pd.date_range("2004-01-01 16:00", "2005-03-10 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"OLD": 100 * np.exp(t * .0003), "NEW": 100 * np.exp(t * .0002),
                             "OTHER": 100 * np.exp(t * .0001)}, index=idx)
    prices = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    event_day = pd.Timestamp("2005-02-15 16:00", tz=idx.tz)
    member.loc[event_day:, "OLD"] = False
    prices.loc[event_day:, "OLD"] = np.nan
    adjusted.loc[event_day:, "OLD"] = np.nan
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    action = CorporateAction("OLD", "stock_merger", event_day, event_day - pd.Timedelta(days=1), 0.,
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=pd.Timestamp("2005-03-03 10:00", tz=idx.tz))
    result = replay_cash_account(prices, prices, scores, member, signals, corporate_actions=[action],
                                 confirmed_complete_corporate_actions=True, session_open_at=opening,
                                 session_close_at=closing)
    feb_end = pd.Timestamp("2005-02-28 16:00", tz=idx.tz)
    assert result.selections[feb_end] == ("NEW",)
    assert result.stock_receivables.at[feb_end, "NEW"] > 0
    audit = audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                           result.positions, result.orders, result.selections, result.events,
                           pd.DataFrame([asdict(action)]), stock_receivables=result.stock_receivables)
    assert audit["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"
    altered = pd.DataFrame([asdict(replace(action, stock_ratio=.75))])
    with pytest.raises(ValueError, match="stock ratio"):
        audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, result.events,
                       altered, stock_receivables=result.stock_receivables)
    # Even a tiny relative change to a copied action field is not a permitted
    # rounding tolerance: it can imply a material quantity at larger notional.
    altered = pd.DataFrame([asdict(replace(action, stock_ratio=.5 * (1 + 5e-11)))])
    with pytest.raises(ValueError, match="stock ratio"):
        audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                       result.positions, result.orders, result.selections, result.events,
                       altered, stock_receivables=result.stock_receivables)


@pytest.mark.parametrize("kind", ["stock_merger", "mixed_merger"])
def test_strategy_audit_preserves_successor_order_when_old_unheld(kind):
    idx = pd.date_range("2004-01-01 16:00", "2005-02-04 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({"OLD": 100 * np.exp(t * .0001), "NEW": 100 * np.exp(t * .0003),
                             "OTHER": 100 * np.exp(t * .0002)}, index=idx)
    prices = adjusted.copy()
    member = pd.DataFrame(True, index=idx, columns=adjusted.columns, dtype="boolean")
    event_day = pd.Timestamp("2005-02-01 16:00", tz=idx.tz)
    member.loc[event_day:, "OLD"] = False
    prices.loc[event_day:, "OLD"] = np.nan
    adjusted.loc[event_day:, "OLD"] = np.nan
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in adjusted.columns}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    signals = [idx[i] for i in range(len(idx) - 1) if idx[i].year >= 2005
               and idx[i].month != idx[i + 1].month]
    opening = pd.Series(idx.normalize() + pd.Timedelta(hours=9, minutes=30), index=idx)
    closing = pd.Series(idx, index=idx)
    cash_terms = ({"value": 0.} if kind == "stock_merger" else
                  {"value": 40., "pay_date": pd.Timestamp("2005-02-03", tz=idx.tz),
                   "pay_available_at": pd.Timestamp("2005-02-03 10:00", tz=idx.tz)})
    action = CorporateAction("OLD", kind, event_day, pd.Timestamp("2005-01-31 16:00", tz=idx.tz),
                             successor_id="NEW", stock_ratio=.5,
                             stock_available_at=pd.Timestamp("2005-02-03 10:00", tz=idx.tz), **cash_terms)
    result = replay_cash_account(prices, prices, scores, member, signals, corporate_actions=[action],
                                 confirmed_complete_corporate_actions=True, session_open_at=opening,
                                 session_close_at=closing)
    order = result.orders[(result.orders.date == event_day) & (result.orders.id == "NEW")].iloc[0]
    assert order.filled_shares > 0 and order.status != "cancelled_event"
    assert audit_strategy(adjusted, prices, prices, member, known, scores, result.daily,
                          result.positions, result.orders, result.selections, result.events,
                          pd.DataFrame([asdict(action)]), stock_receivables=result.stock_receivables)["strategy_conformance"] == "pass"
    assert audit_ledger(result.daily, result.positions, result.orders, result.events, prices, prices,
                        opening, closing, result.stock_receivables)["arithmetic"] == "pass"
