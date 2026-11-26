"""Cash/right separation, missing evidence and default native behavior."""
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position


def event(**extra):
    return {"symbol": "A.US", "kind": "merger", "date": "2025-08-28", "notice_date": "2025-08-26",
            "last_trade_date": "2025-08-27", "amount": 11.45, "source": "official-fixture",
            "us_contingent_merger_contract": True, "rights_id": "DAP-fixture",
            "rights_source": "official-right-terms-fixture", "right_units_per_share": 1,
            "right_max_cash": 3, "right_scenario_mark": 0, "right_transferable": False,
            "valuation_scenario_source": "explicit fixed scenario, not a market quote", **extra}


def make(e, policy="zero"):
    return GlobalEquityEngine({"us_cash_account": True, "us_whole_shares": True,
        "us_unknown_cash_claim_value": policy,
        "us_settlement_dates": [str(d.date()) for d in pd.bdate_range("2025-08-01", "2025-10-01")],
        "us_corporate_actions": [e]}, market="us")


@pytest.mark.parametrize("mark", [0, 3])
@pytest.mark.parametrize("policy", ["gross", "zero"])
def test_known_cash_never_disappears_and_right_value_never_becomes_buying_power(mark, policy):
    e = make(event(right_scenario_mark=mark), policy)
    e.capital = 0
    e.positions["A.US"] = Position("A.US", 1, 10, pd.Timestamp("2025-08-01"), 100)
    ts = pd.Timestamp("2025-08-28")
    e.before_rebalance_bar(ts, {}, [])
    assert "A.US" not in e.positions
    assert e.capital == pytest.approx(1145 + 100 * mark)
    assert e.available_cash(ts) == pytest.approx(0)
    assert e.available_cash(pd.Timestamp("2025-09-30")) == pytest.approx(0)
    claim, = e._contingent_merger_claims
    assert claim["cash_entitlement"] == pytest.approx(1145)
    assert claim["right_quantity"] == 100
    assert claim["right_realization_unknown"] and not claim["cash_payment_verified"]
    assert not e.fill_records
    e.before_rebalance_bar(pd.Timestamp("2025-09-01"), {}, [])
    assert len(e._contingent_merger_claims) == 1


@pytest.mark.parametrize("extra", [{"right_transferable": True}, {"right_scenario_mark": 3.01},
    {"right_scenario_mark": float("nan")}, {"right_units_per_share": True},
    {"source": ""}, {"rights_source": ""}, {"valuation_scenario_source": ""},
    {"notice_date": "2025-08-28"}, {"pay_date": "2025-08-28"}, {"child": "B.US"}])
def test_missing_or_conflicting_evidence_fails(extra):
    with pytest.raises(ValueError):
        make(event(**extra))


def test_unheld_merger_creates_no_receipt_and_legacy_unknown_still_fails():
    e = make(event())
    e.before_rebalance_bar(pd.Timestamp("2025-08-28"), {}, [])
    assert not e._contingent_merger_claims
    unknown = make({"symbol": "A.US", "kind": "unsupported", "date": "2025-08-28", "source": "fixture"})
    unknown.positions["A.US"] = Position("A.US", 1, 10, pd.Timestamp("2025-08-01"), 100)
    with pytest.raises(ValueError, match="UNRESOLVED_MATERIAL_ACTION"):
        unknown.before_rebalance_bar(pd.Timestamp("2025-08-28"), {}, [])
