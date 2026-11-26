"""Source timing, whole stock, and unrelated holdings must survive 1:1 succession."""
import pandas as pd
import pytest

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.models import Position

DAY = pd.Timestamp("2025-08-28")
SESSIONS = ["2025-08-27","2025-08-28","2025-08-29","2025-09-02","2025-09-03","2025-09-04","2025-09-05","2025-09-08"]


def event(**changes):
    result = dict(symbol="A.US",child="B.US",kind="merger",date="2025-08-28",legal_date="2025-08-28",last_trade_date="2025-08-27",
        amount=0.,ratio=1.,source="fixture-completion",completion_source="fixture-completion",stock_entitlement_source="fixture-terms",
        stock_entitlement_id="fixture-A-to-B",us_sourced_stock_successor_contract=True,
        old_issuer_cik="0000000001",new_issuer_cik="0000000002",old_share_class="Common stock",new_share_class="Common stock",
        old_security_type="common_stock",new_security_type="common_stock",quote_currency="USD",completion_confirmed=True,
        completion_published_at="2025-08-28T12:30:00Z",completion_available_at="2025-08-28T13:30:00Z",
        availability_source="fixture-clock",availability_model="publication plus one hour",
        broker_delivery_certified=False,stock_delivery_model="effective_session_then_native_liquidation")
    return {**result,**changes}


def make(actions=None, **changes):
    cfg = dict(us_cash_account=True,us_whole_shares=True,interval="1D",us_settlement_dates=SESSIONS,
        us_corporate_actions=actions or [event()],us_unknown_cash_claim_value="zero",
        us_commission=0.,us_minimum_fee=0.,slippage_us=0.)
    return GlobalEquityEngine({**cfg,**changes},market="us")


def quotes():
    return {"B.US":pd.DataFrame(dict(open=40.,high=41.,low=39.,close=40.,volume=1_000_000.),index=pd.DatetimeIndex(SESSIONS[1:]))}


def holding(symbol, size, price=50.):
    return Position(symbol,1,price,pd.Timestamp("2025-08-01"),size)


def test_source_approved_transfer_keeps_existing_child_and_only_sells_received_sleeve():
    engine = make()
    engine.capital = 10.
    engine.positions = {"A.US":holding("A.US",13),"B.US":holding("B.US",7,38.)}
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert set(engine.positions) == {"B.US"} and engine.positions["B.US"].size == 20
    assert engine.positions["B.US"].entry_price == pytest.approx((650+7*38)/20)
    assert engine.capital == engine.available_cash(DAY) == 10.
    assert not engine._cash_receivables and not engine.fill_records
    (claim,) = engine._stock_successor_entitlements
    assert claim["parent_quantity"] == claim["whole_child_quantity"] == 13
    assert claim["cash_created"] == claim["fractional_shares_created"] == 0
    assert not claim["broker_delivery_certified"]
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert len(engine._stock_successor_entitlements) == 1
    engine.before_rebalance_bar(pd.Timestamp("2025-08-29"),quotes(),[])
    assert len(engine.fill_records) == 1 and engine.fill_records[0].signed_quantity == -13
    assert engine.positions["B.US"].size == 7
    assert engine.available_cash(pd.Timestamp("2025-08-29")) == 10.
    assert engine.available_cash(pd.Timestamp("2025-09-03")) == 530.


def test_two_old_classes_can_deliver_one_common_successor_without_replacing_existing_holding():
    other = event(symbol="D.US",stock_entitlement_id="fixture-D-to-B",old_issuer_cik="0000000003",old_share_class="Other common class")
    engine = make([event(),other])
    engine.capital = 10.
    engine.positions = {"A.US":holding("A.US",13),"D.US":holding("D.US",5),"B.US":holding("B.US",7)}
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert engine.positions["B.US"].size == 25 and len(engine._stock_successor_entitlements) == 2
    assert engine._pending_child_sales["B.US"]["size"] == 18
    engine.before_rebalance_bar(pd.Timestamp("2025-08-29"),quotes(),[])
    assert engine.positions["B.US"].size == 7 and engine.fill_records[0].signed_quantity == -18
    assert engine.capital == 730.


@pytest.mark.parametrize("change",[
    dict(us_sourced_stock_successor_contract="true"),dict(ratio=.5),dict(ratio=True),dict(amount=5.),
    dict(child="A.US"),dict(old_issuer_cik="1"),dict(new_share_class=""),dict(new_security_type="preferred_stock"),
    dict(quote_currency="HKD"),dict(completion_confirmed=False),dict(broker_delivery_certified=True),
    dict(stock_delivery_model="broker_received"),dict(us_stock_merger_cil_contract=True),dict(contingent_right=True),
    dict(completion_available_at="2025-08-28"),dict(completion_available_at="2025-08-28T13:29:59Z"),
    dict(completion_published_at="2025-08-28T12:30:01Z",completion_available_at="2025-08-28T13:30:01Z"),
    dict(legal_date="2025-08-29"),dict(pay_date="2025-09-02")])
def test_rejects_unsupported_terms_and_late_or_fabricated_availability(change):
    with pytest.raises(ValueError):
        make([event(**change)])


@pytest.mark.parametrize("change",[dict(us_cash_account=False),dict(us_whole_shares=False),dict(interval="1m")])
def test_explicit_contract_requires_daily_us_cash_whole_share_mode(change):
    with pytest.raises(ValueError):
        make(**change)


@pytest.mark.parametrize("problem",["missing_child","invalid_child","fractional_parent"])
def test_failed_transfer_does_not_remove_parent_or_credit_cash(problem):
    engine = make()
    engine.capital = 10.
    engine.positions = {"A.US":holding("A.US",13.5 if problem == "fractional_parent" else 13)}
    data = {} if problem == "missing_child" else quotes()
    if problem == "invalid_child":
        data["B.US"].loc[DAY,"high"] = 39.
    with pytest.raises(ValueError):
        engine.before_rebalance_bar(DAY,data,[])
    assert engine.capital == 10. and set(engine.positions) == {"A.US"}
    assert not engine._stock_successor_entitlements and not engine._cash_receivables


def test_duplicate_id_and_inconsistent_replay_cannot_double_deliver():
    with pytest.raises(ValueError,match="duplicate"):
        make([event(),event(symbol="D.US")])
    engine = make()
    parent = holding("A.US",13)
    engine.positions = {"A.US":parent}
    engine.before_rebalance_bar(DAY,quotes(),[])
    engine.positions["A.US"] = parent
    engine._event_cursor = 0
    with pytest.raises(ValueError,match="already credited"):
        engine.before_rebalance_bar(DAY,quotes(),[])
    assert engine.positions["B.US"].size == 13 and len(engine._stock_successor_entitlements) == 1


@pytest.mark.parametrize("flag",[{},dict(us_sourced_stock_successor_contract=False)])
def test_absent_or_false_preserves_legacy_delivery(flag):
    old = dict(symbol="A.US",child="B.US",kind="merger",date="2025-08-28",amount=0.,ratio=1.,source="legacy",**flag)
    engine = make([old])
    engine.positions = {"A.US":holding("A.US",13)}
    engine.before_rebalance_bar(DAY,quotes(),[])
    assert engine.positions["B.US"].size == 13 and not engine._stock_successor_entitlements


def test_dst_open_is_not_mistaken_for_standard_time_open():
    # March15 is already daylight time: 14:00 UTC is after the 13:30 open.
    with pytest.raises(ValueError,match="processing open"):
        make([event(date="2022-03-15",legal_date="2022-03-14",last_trade_date="2022-03-14",
                    completion_published_at="2022-03-15T13:00:00Z",completion_available_at="2022-03-15T14:00:00Z")])
