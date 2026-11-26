"""Unconfirmed bonus rights are neither tradable inventory nor spendable cash."""

import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def bonus(**changes):
    return {
        "symbol": "0003.HK",
        "kind": "bonus",
        "date": "2021-06-04",
        "priority": 2,
        "source": "fixture-issuer-terms",
        "notice_date": "2021-04-22",
        "record_date": "2021-06-10",
        "bonus_numerator": 1,
        "bonus_denominator": 20,
        "hk_bonus_entitlement_contract": True,
        "custody_status": "unconfirmed",
        "custody_delivery_date": None,
        "fractional_policy": "reject_nonintegral",
        "dividends_from": "2021-06-22",
        "rights_notice_date": "2021-06-21",
        "rights_source": "fixture-actual-issuer-issuance",
        **changes,
    }


def engine(value="gross", events=None):
    return GlobalEquityEngine(
        {
            "hk_cash_account": True,
            "hk_require_explicit_lots": True,
            "hk_lot_sizes": {"0003.HK": 1000},
            "hk_unknown_cash_claim_value": "gross",
            "hk_bonus_claim_value": value,
            "hk_corporate_actions": events if events is not None else [bonus()],
            "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2021-05-01", "2022-01-31")],
            "position_adjustment": "rebalance",
            "hk_all_in_fee_bps": 0,
            "hk_minimum_fee": 0,
            "slippage_hk": 0,
        },
        market="hk",
    )


def seed(e, size=1000):
    e.capital = 10000
    e.positions["0003.HK"] = Position("0003.HK", 1, 20, pd.Timestamp("2021-06-01"), size)


def quotes(index):
    return {"0003.HK": pd.DataFrame({"open": 18.0, "close": 19.0, "volume": 1000000}, index=pd.to_datetime(index))}


@pytest.mark.parametrize("value,amount", [("gross", 950), ("zero", 0)])
def test_bonus_is_a_separate_unspendable_right_and_never_changes_parent_inventory(value, amount):
    e = engine(value)
    seed(e)
    data = quotes(["2021-06-04", "2021-06-21", "2021-06-22"])
    day = pd.Timestamp("2021-06-04")
    e.before_rebalance_bar(day, data, list(data))
    e.after_rebalance_bar(day, data, list(data))
    assert e.positions["0003.HK"].size == 1000 and e.positions["0003.HK"].entry_price == 20
    assert e._bonus_claims[0]["quantity"] == 50 and e._cash_receivables[0]["date"] is None
    assert e.capital == 10000 + amount and e.available_cash(day) == 10000
    assert not e.fill_records and e._action_journal[0]["tradable_bonus_quantity"] == 0
    for d in ["2021-06-21", "2021-06-22"]:
        e.before_rebalance_bar(pd.Timestamp(d), data, list(data))
        e.after_rebalance_bar(pd.Timestamp(d), data, list(data))
    assert e.available_cash(pd.Timestamp("2021-06-23")) == 10000 and not e.fill_records


def test_native_parent_sale_does_not_sell_or_discard_bonus_and_later_dividend_survives():
    events = [
        {"symbol": "0003.HK", "kind": "dividend", "date": "2021-06-04", "amount": 0.23, "source": "fixture"},
        bonus(),
        {"symbol": "0003.HK", "kind": "dividend", "date": "2021-06-23", "amount": 0.1, "source": "fixture"},
    ]
    e = engine(events=events)
    seed(e)
    dates = pd.to_datetime(["2021-06-04", "2021-06-22", "2021-06-23"])
    data = quotes(dates)
    close = data["0003.HK"].close.to_frame("0003.HK")
    e._execute_bars(dates, data, close, pd.DataFrame({"0003.HK": 0.0}, index=dates), ["0003.HK"])
    assert not e.positions and len(e.fill_records) == 1
    assert e.fill_records[0].signed_quantity == -1000  # never 1050 or a fabricated50-share odd-lot sale
    assert e._bonus_claims[0]["quantity"] == 50
    divs = [r for r in e._action_journal if r["kind"] == "dividend"]
    assert [r["dividend_entitled_size"] for r in divs] == [1000, 50]
    assert [r["held_size"] for r in divs] == [1000, 0]
    assert e.equity_snapshots[-1].equity == pytest.approx(10000 + 18000 + 230 + 5 + 950)
    assert e.available_cash(dates[-1]) == 28000


def test_ex_date_purchase_does_not_receive_previous_holders_bonus():
    e = engine()
    e.capital = 30000
    day = pd.Timestamp("2021-06-04")
    data = quotes([day])
    e.before_rebalance_bar(day, data, list(data))
    e.positions["0003.HK"] = Position("0003.HK", 1, 18, day, 1000)
    e.after_rebalance_bar(day, data, list(data))
    assert not e._bonus_claims and not e._action_journal


def test_fractional_allocation_does_not_invent_a_holder_cash_payment():
    e = engine()
    seed(e, 1001)
    with pytest.raises(ValueError, match="UNKNOWN_BONUS_FRACTIONAL"):
        e.before_rebalance_bar(pd.Timestamp("2021-06-04"), quotes(["2021-06-04"]), ["0003.HK"])
    assert e.capital == 10000 and not e._cash_receivables and not e.fill_records
    assert e.positions["0003.HK"].size == 1001


@pytest.mark.parametrize(
    "changes",
    [
        {"custody_delivery_date": "2021-06-22"},
        {"custody_status": "delivered"},
        {"pay_date": "2021-06-22"},
        {"notice_date": "2021-06-05"},
        {"record_date": "2021-06-03"},
        {"bonus_numerator": True},
        {"bonus_denominator": 0},
        {"fractional_policy": "sell_at_open"},
        {"rights_notice_date": "2021-06-23"},
        {"rights_source": ""},
        {"hk_bonus_entitlement_contract": False},
    ],
)
def test_invalid_contract_cannot_treat_posting_or_listing_as_broker_delivery(changes):
    with pytest.raises(ValueError):
        engine(events=[bonus(**changes)])


def test_duplicate_split_bonus_cannot_double_count_entitlements():
    split = {"symbol": "0003.HK", "kind": "split", "date": "2021-06-04", "ratio": 1.05, "source": "fixture"}
    for extra in [bonus(), split]:
        with pytest.raises(ValueError, match="duplicate bonus/split"):
            engine(events=[bonus(), extra])


def test_unknown_action_or_missing_quote_on_an_unsold_claim_fails_even_without_parent():
    e = engine(
        events=[
            bonus(),
            {"symbol": "0003.HK", "kind": "unsupported", "terminal": False, "date": "2021-06-23", "source": "fixture"},
        ]
    )
    seed(e)
    e.before_rebalance_bar(pd.Timestamp("2021-06-04"), quotes(["2021-06-04"]), ["0003.HK"])
    e.positions.clear()
    with pytest.raises(ValueError, match="MISSING_BONUS_CLAIM_QUOTE"):
        e.before_rebalance_bar(pd.Timestamp("2021-06-22"), {}, [])
    with pytest.raises(ValueError, match="UNSUPPORTED_PENDING_BONUS_ACTION"):
        e.before_rebalance_bar(pd.Timestamp("2021-06-23"), quotes(["2021-06-23"]), ["0003.HK"])


def test_future_issuance_evidence_cannot_add_a_past_dividend_or_change_past_marks():
    a, b = engine(), engine(events=[bonus(dividends_from="2021-08-02", rights_notice_date="2021-07-30")])
    data = quotes(["2021-06-04", "2021-06-18"])
    for e in [a, b]:
        seed(e)
        for day in data["0003.HK"].index:
            e.before_rebalance_bar(day, data, list(data))
            e.after_rebalance_bar(day, data, list(data))
        assert e._bonus_dividend_quantity("0003.HK", pd.Timestamp("2021-06-18")) == 0
    assert a.capital == b.capital and a._bonus_claim_journal == b._bonus_claim_journal
