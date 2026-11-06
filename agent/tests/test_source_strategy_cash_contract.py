"""Native cash, board-lot and volume admission for the source strategy batch."""

import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def hk_engine(**overrides):
    return GlobalEquityEngine(
        {
            "initial_cash": 1000,
            "hk_cash_account": True,
            "hk_require_explicit_lots": True,
            "hk_lot_sizes": {"0001.HK": 10, "0005.HK": 10},
            "hk_all_in_fee_bps": 0,
            "hk_minimum_fee": 0,
            "slippage_hk": 0,
            "position_adjustment": "rebalance",
            "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2025-01-01", "2025-02-01")],
            **overrides,
        },
        market="hk",
    )


def test_hk_sale_cash_waits_through_t2_close():
    e = hk_engine()
    dates = pd.bdate_range("2025-01-06", periods=5)
    data = {s: pd.DataFrame({"open": 10, "close": 10, "volume": 1000000}, index=dates) for s in ["0001.HK", "0005.HK"]}
    targets = pd.DataFrame({"0001.HK": [1, 0, 0, 0, 0], "0005.HK": [0, 1, 1, 1, 1]}, index=dates)
    e.prepare_market_data(data)
    e._execute_bars(dates, data, pd.DataFrame({s: f.close for s, f in data.items()}), targets, list(data))
    buys = [f for f in e.fill_records if f.symbol == "0005.HK" and f.action == "open"]
    assert len(buys) == 1 and buys[0].timestamp == pd.Timestamp("2025-01-10")
    assert e._cash_journal[1]["available_cash"] == 0
    assert e._cash_journal[3]["available_cash"] == 0
    assert all(abs(f.signed_quantity) % 10 == 0 for f in e.fill_records)


@pytest.mark.parametrize("mode,amount", [("gross", 20), ("zero", 0)])
def test_hk_unknown_dividends_are_valued_but_never_spent(mode, amount):
    e = hk_engine(
        hk_unknown_cash_claim_value=mode,
        hk_corporate_actions=[
            {"symbol": "0001.HK", "date": "2025-01-06", "kind": "dividend", "amount": 2, "source": "fixture"}
        ],
    )
    e.capital = 0
    e.positions["0001.HK"] = Position("0001.HK", 1, 100, pd.Timestamp("2025-01-03"), 10)
    day = pd.Timestamp("2025-01-06")
    data = {"0001.HK": pd.DataFrame({"open": 98, "close": 98}, index=[day])}
    e.before_rebalance_bar(day, data, list(data))
    assert e.capital == amount and e.available_cash(day) == 0
    assert e.available_cash(pd.Timestamp("2025-02-01")) == 0


def test_hk_explicit_lot_and_fee_envelope():
    e = hk_engine(hk_all_in_fee_bps=50, hk_minimum_fee=15)
    e._active_symbol = "0001.HK"
    assert e.round_size(19, 10) == 10
    assert e.calc_commission(10, 10, 1, True) == 15
    assert e.calc_commission(1000, 10, 1, False) == 50
    assert e.calc_commission(0, 10, 1, False) == 0
    e._active_symbol = "2800.HK"
    with pytest.raises(ValueError, match="missing explicit HK"):
        e.round_size(1000, 20)


@pytest.mark.parametrize("lot", [0, -1, 1.5, True, float("nan")])
def test_invalid_explicit_lots_fail(lot):
    with pytest.raises(ValueError):
        hk_engine(hk_lot_sizes={"0001.HK": lot})


def test_held_hk_material_action_cannot_invent_an_odd_lot_fill():
    e = hk_engine(
        hk_corporate_actions=[
            {"symbol": "0001.HK", "date": "2025-01-06", "kind": "split", "ratio": 1.5, "source": "fixture"}
        ]
    )
    e.positions["0001.HK"] = Position("0001.HK", 1, 100, pd.Timestamp("2025-01-03"), 10)
    with pytest.raises(ValueError, match="UNSUPPORTED_HK_CORPORATE_ACTION"):
        e.before_rebalance_bar(pd.Timestamp("2025-01-06"), {}, [])


def test_us_2017_t3_transition_uses_supplied_bank_calendar():
    days = [str(d.date()) for d in pd.bdate_range("2017-08-28", "2017-09-15") if str(d.date()) != "2017-09-04"]
    e = GlobalEquityEngine({"us_cash_account": True, "us_whole_shares": True, "us_settlement_dates": days})
    assert e._settlement_date(pd.Timestamp("2017-09-01")) == "2017-09-07"
    assert e._settlement_date(pd.Timestamp("2017-09-05")) == "2017-09-07"


def test_cash_market_contract_mismatch_fails_at_construction():
    with pytest.raises(ValueError, match="match execution market"):
        GlobalEquityEngine(
            {
                "hk_cash_account": True,
                "hk_require_explicit_lots": True,
                "hk_settlement_dates": ["2025-01-06", "2025-01-07", "2025-01-08"],
            },
            market="us",
        )


def fill(engine, day, quantity):
    engine._record_fill(
        symbol="0001.HK",
        timestamp=day,
        action="open",
        signed_quantity=quantity,
        execution_price=10,
        fee=0,
        margin=10 * abs(quantity),
        leverage=1,
        reason="capacity_fixture",
    )


def test_capacity_is_cumulative_absolute_quantity_and_uses_previous_volume():
    e = hk_engine(equity_max_previous_volume_fraction=0.001)
    dates = pd.bdate_range("2025-01-03", periods=2)
    data = {"0001.HK": pd.DataFrame({"open": 10, "close": 10, "volume": [100000, 10000000]}, index=dates)}
    e.before_rebalance_bar(dates[1], data, list(data))
    fill(e, dates[1], 60)
    fill(e, dates[1], -40)
    with pytest.raises(ValueError, match="UNKNOWN_CAPACITY_LIMIT"):
        fill(e, dates[1], 1)
    assert len(e.fill_records) == 2


@pytest.mark.parametrize("previous,current", [(0, 100), (100, 0), (float("nan"), 100), (100, float("inf"))])
def test_capacity_missing_or_nontrading_volume_fails_closed(previous, current):
    e = hk_engine(equity_max_previous_volume_fraction=0.001)
    dates = pd.bdate_range("2025-01-03", periods=2)
    data = {"0001.HK": pd.DataFrame({"open": 10, "close": 10, "volume": [previous, current]}, index=dates)}
    e.before_rebalance_bar(dates[1], data, list(data))
    with pytest.raises(ValueError, match="UNKNOWN_CAPACITY_VOLUME"):
        fill(e, dates[1], 1)
    assert not e.fill_records


@pytest.mark.parametrize("value", [0, -1, 1.01, True, float("nan")])
def test_capacity_fraction_validation(value):
    with pytest.raises(ValueError, match="equity_max_previous_volume_fraction"):
        hk_engine(equity_max_previous_volume_fraction=value)
