from decimal import Decimal

import pytest

from src.trading.connectors.binance import sdk
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_order_recovery import reconcile_usdm_limit_order


INTENT = {
    "symbol": "HYPEUSDT", "positionSide": "BOTH", "side": "SELL", "type": "LIMIT",
    "price": "63.123", "quantity": "0.12", "reduceOnly": "true", "newClientOrderId": "leo-next",
}


def snapshot(status, executed, **changes):
    return {
        "symbol": "HYPEUSDT", "positionSide": "BOTH", "side": "SELL", "type": "LIMIT",
        "clientOrderId": "leo-next", "orderId": 123, "origQty": "0.120", "price": "63.1230",
        "reduceOnly": True, "executedQty": executed, "status": status, **changes,
    }


def test_missing_exchange_order_keeps_previously_reserved_reduction():
    order = reconcile_usdm_limit_order(INTENT, Decimal("0.03"), None, known_order_id=123)
    assert order.status == "UNKNOWN"
    assert order.remaining_reduction_reservation == Decimal("0.09")
    assert not order.can_release_order


def test_partial_then_terminal_releases_only_after_fill_reconciliation():
    partial = reconcile_usdm_limit_order(INTENT, Decimal("0.03"), snapshot("PARTIALLY_FILLED", "0.03"))
    assert partial.remaining_reduction_reservation == Decimal("0.09")
    assert not partial.can_release_order
    canceled = snapshot("CANCELED", "0.06")
    before = reconcile_usdm_limit_order(INTENT, Decimal("0.03"), canceled, known_order_id=123)
    assert before.unreconciled_fill_quantity == Decimal("0.03")
    assert before.remaining_reduction_reservation == Decimal("0.09")
    assert not before.can_release_order
    after = reconcile_usdm_limit_order(INTENT, Decimal("0.06"), canceled, known_order_id=123)
    assert after.remaining_reduction_reservation == 0
    assert after.can_release_order


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (snapshot("CANCELED", "0.02"), "cumulative executions"),
        (snapshot("FILLED", "0.08"), "cumulative executions"),
        (snapshot("CANCELED", "0.03", orderId=124), "order identifier"),
        (snapshot("CANCELED", "0.03", clientOrderId="different"), "order identity"),
        (snapshot("CANCELED", "0.03", reduceOnly=False), "order identity"),
    ],
)
def test_stale_or_mismatched_order_response_is_rejected(response, message):
    with pytest.raises(UsdMObservationError, match=message):
        reconcile_usdm_limit_order(INTENT, Decimal("0.03"), response, known_order_id=123)


@pytest.fixture()
def order_reader(monkeypatch):
    class MissingOrder(Exception):
        pass

    class StubExchange:
        urls = {"api": {
            "fapiPrivate": "https://fapi.binance.com/fapi/v1",
            "fapiPrivateV2": "https://fapi.binance.com/fapi/v2",
            "fapiPrivateV3": "https://fapi.binance.com/fapi/v3",
        }}

        def __init__(self):
            self.calls = []
            self.response = snapshot("CANCELED", "0.03")
            self.trades = []

        def fapiprivate_get_order(self, params):
            self.calls.append(params)
            if isinstance(self.response, Exception):
                raise self.response
            return self.response

        def fapiprivate_get_usertrades(self, params):
            self.calls.append(params)
            return self.trades

    client = StubExchange()
    monkeypatch.setattr(sdk, "_exchange", lambda config: client)
    monkeypatch.setattr(sdk, "_require_ccxt", lambda: type("Ccxt", (), {"OrderNotFound": MissingOrder}))
    config = sdk.BinanceConfig.from_mapping({
        "api_key": "fixture", "api_secret": "fixture", "market_type": "usdm", "profile": "live-readonly",
    })
    return config, client, MissingOrder


def test_connector_uses_private_get_for_one_bound_order(order_reader):
    config, client, _ = order_reader
    result = sdk.read_usdm_limit_order_recovery(config, INTENT, Decimal("0.03"), known_order_id=123)
    assert result.can_release_order
    assert client.calls == [{"symbol": "HYPEUSDT", "origClientOrderId": "leo-next"}]


def test_connector_does_not_infer_terminal_state_from_order_not_found(order_reader):
    config, client, missing = order_reader
    client.response = missing()
    result = sdk.read_usdm_limit_order_recovery(config, INTENT, Decimal("0.03"))
    assert result.status == "UNKNOWN"
    assert not result.can_release_order
    assert result.remaining_reduction_reservation == Decimal("0.09")


def test_connector_rejects_unapproved_order_endpoint_before_network_read(order_reader):
    config, client, _ = order_reader
    client.urls["api"]["fapiPrivate"] = "https://sandbox.invalid/fapi/v1"
    with pytest.raises(UsdMObservationError, match="unapproved host"):
        sdk.read_usdm_limit_order_recovery(config, INTENT, Decimal("0.03"))
    assert client.calls == []


def test_connector_propagates_other_query_failures(order_reader):
    config, client, _ = order_reader
    client.response = TimeoutError()
    with pytest.raises(TimeoutError):
        sdk.read_usdm_limit_order_recovery(config, INTENT, Decimal("0.03"))


def trade(trade_id, quantity, **changes):
    return {"symbol": "HYPEUSDT", "positionSide": "BOTH", "side": "SELL", "buyer": False,
            "orderId": 123, "id": trade_id, "time": 1796373339123, "qty": quantity, "price": "63.123",
            "commission": "-0.0001", "commissionAsset": "USDT", "realizedPnl": "0.03", "maker": True, **changes}


def test_fill_evidence_keeps_reservation_until_durable_fills_and_deduplicates(order_reader):
    config, client, _ = order_reader
    client.response = snapshot("CANCELED", "0.06")
    client.trades = [trade(2, "0.03"), trade(1, "0.03"), trade(2, "0.030")]
    evidence = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)
    assert client.calls == [
        {"symbol": "HYPEUSDT", "origClientOrderId": "leo-next"},
        {"symbol": "HYPEUSDT", "orderId": 123, "limit": 1000},
        {"symbol": "HYPEUSDT", "origClientOrderId": "leo-next"},
    ]
    assert [fill.trade_id for fill in evidence.new_fills] == [1, 2]
    assert evidence.new_fills[0].commission == Decimal("-0.0001")
    assert evidence.recovery.remaining_reduction_reservation == Decimal("0.12")
    assert not evidence.recovery.can_release_order
    still_open = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, evidence.new_fills[:1], known_order_id=123)
    assert still_open.new_fills == evidence.new_fills[1:]
    assert not still_open.recovery.can_release_order
    released = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, evidence.new_fills, known_order_id=123)
    assert released.new_fills == ()
    assert released.recovery.can_release_order


@pytest.mark.parametrize(("rows", "reason"), [
    ([trade(1, "0.03")], "reported execution quantity"),
    ([trade(1, "0.06", orderId=124)], "does not belong"),
    ([trade(1, "0.06"), trade(1, "0.06", commission="0.002")], "Conflicting Binance trades"),
])
def test_fill_evidence_rejects_gaps_manual_orders_and_conflicting_duplicates(order_reader, rows, reason):
    config, client, _ = order_reader
    client.response = snapshot("CANCELED", "0.06")
    client.trades = rows
    with pytest.raises(UsdMObservationError, match=reason):
        sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)


def test_fill_evidence_rejects_changed_durable_trade(order_reader):
    config, client, _ = order_reader
    client.trades = [trade(1, "0.03")]
    prior = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)
    client.trades = [trade(2, "0.03")]
    with pytest.raises(UsdMObservationError, match="omits or changes a durable fill"):
        sdk.read_usdm_limit_order_fill_evidence(config, INTENT, prior.new_fills, known_order_id=123)


def test_fill_evidence_pauses_when_the_order_changes_during_readback(order_reader, monkeypatch):
    config, client, _ = order_reader
    responses = iter([snapshot("PARTIALLY_FILLED", "0.03"), snapshot("CANCELED", "0.03")])
    monkeypatch.setattr(client, "fapiprivate_get_order", lambda params: next(responses))
    with pytest.raises(UsdMObservationError, match="changed during trade reconciliation"):
        sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)


def test_fill_evidence_unknown_does_not_query_trades_or_release_capacity(order_reader):
    config, client, missing = order_reader
    client.response = missing()
    evidence = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)
    assert evidence.recovery.status == "UNKNOWN"
    assert evidence.recovery.remaining_reduction_reservation == Decimal("0.12")
    assert not evidence.recovery.can_release_order
    assert evidence.new_fills == ()
    assert len(client.calls) == 1


def test_new_order_needs_only_one_signed_read_until_execution_changes(order_reader):
    config, client, _ = order_reader
    client.response = snapshot("NEW", "0")
    evidence = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)
    assert evidence.recovery.status == "NEW" and not evidence.recovery.can_release_order
    assert evidence.new_fills == ()
    assert client.calls == [{"symbol": "HYPEUSDT", "origClientOrderId": "leo-next"}]

    client.calls.clear()
    client.response = snapshot("PARTIALLY_FILLED", "0.03")
    client.trades = [trade(1, "0.03")]
    evidence = sdk.read_usdm_limit_order_fill_evidence(config, INTENT, [], known_order_id=123)
    assert len(client.calls) == 3 and [fill.trade_id for fill in evidence.new_fills] == [1]
