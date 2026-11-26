"""Cash merger halt is an explicit valuation contract, not a synthetic fill."""
import pandas as pd
import pytest
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def make(event):
    return GlobalEquityEngine({"hk_cash_account": True, "hk_require_explicit_lots": True,
        "hk_lot_sizes": {"0011.HK": 100}, "hk_unknown_cash_claim_value": "gross",
        "hk_settlement_dates": [str(d.date()) for d in pd.bdate_range("2026-01-01", "2026-03-01")],
        "hk_corporate_actions": [event]}, market="hk")


def contract():
    return {"symbol":"0011.HK", "date":"2026-01-26", "kind":"merger", "amount":155,
            "source":"fixture-official-scheme", "hk_cash_merger_contract":True,
            "last_trade_date":"2026-01-14", "notice_date":"2025-12-15"}


def test_announced_halt_retains_position_until_cash_entitlement_without_creating_bars():
    e = make(contract())
    e.capital = 0
    e.positions["0011.HK"] = Position("0011.HK", 1, 150, pd.Timestamp("2025-12-01"), 100)
    data = {"0011.HK": pd.DataFrame({"open":[154.3],"close":[154.3]}, index=pd.to_datetime(["2026-01-14"]))}
    e.before_rebalance_bar(pd.Timestamp("2026-01-15"), data, list(data))
    assert e.positions["0011.HK"].size == 100 and len(data["0011.HK"]) == 1
    e.before_rebalance_bar(pd.Timestamp("2026-01-26"), data, list(data))
    assert "0011.HK" not in e.positions and e.capital == 15500
    assert e.available_cash(pd.Timestamp("2026-02-10")) == 0  # dispatch deadline is not receipt evidence
    assert not e.fill_records


def test_unannounced_gap_and_terminal_stop_fail_instead_of_using_stale_trade_price():
    e = make(contract())
    e.positions["0011.HK"] = Position("0011.HK", 1, 150, pd.Timestamp("2025-12-01"), 100)
    data = {"0011.HK": pd.DataFrame({"open":[154.3],"close":[154.3]}, index=pd.to_datetime(["2026-01-13"]))}
    with pytest.raises(ValueError, match="MISSING_HELD"):
        e.before_rebalance_bar(pd.Timestamp("2026-01-15"), data, list(data))
    data["0011.HK"].index = pd.to_datetime(["2026-01-14"])
    e._capacity_frames = data
    with pytest.raises(ValueError, match="UNTRADEABLE_TERMINAL"):
        e.can_liquidate_at_end("0011.HK", pd.Timestamp("2026-01-20"))


def test_cash_only_contract_rejects_child_and_future_notice():
    for extra in ({"child":"0005.HK"}, {"notice_date":"2026-01-16"}, {"amount":0}):
        with pytest.raises(ValueError):
            make({**contract(), **extra})


def test_unheld_nonterminal_unknown_action_does_not_delete_the_issuer_forever():
    event = {"symbol":"0011.HK", "date":"2026-01-14", "kind":"unsupported", "terminal":False, "source":"fixture"}
    e = make(event)
    e.before_rebalance_bar(pd.Timestamp("2026-01-14"), {}, [])
    assert "0011.HK" not in e._terminated
