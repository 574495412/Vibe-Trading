from decimal import Decimal

import pytest

from src.trading.connectors.binance import sdk
from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_grid_startup import (
    UsdMGridAccountRequirements,
    UsdMOwnedLimitOrder,
    verify_usdm_grid_startup,
)


SYMBOL = "HYPEUSDT"


def working_order(client_id, order_id, side, filled="0", quantity="0.20"):
    reduction = side == "SELL"
    request = {"symbol": SYMBOL, "type": "LIMIT", "positionSide": "BOTH", "side": side,
               "newClientOrderId": client_id, "price": "63.001", "quantity": quantity,
               "reduceOnly": "true" if reduction else "false"}
    raw = {**request, "clientOrderId": client_id, "orderId": order_id, "reduceOnly": reduction,
           "executedQty": filled, "origQty": quantity, "status": "NEW" if filled == "0" else "PARTIALLY_FILLED",
           "updateTime": 30}
    return UsdMOwnedLimitOrder(request, order_id, Decimal(filled)), raw


@pytest.fixture()
def baseline():
    buy, buy_row = working_order("leo-buy", 7, "BUY")
    sell, sell_row = working_order("leo-sell", 8, "SELL", filled="0.05")
    raw = {"mode": {"dualSidePosition": False},
           "positions": [{"symbol": SYMBOL, "positionSide": "BOTH", "marginAsset": "USDT",
                          "positionAmt": "0.15", "entryPrice": "63.000", "updateTime": 30}],
           "open_orders": [buy_row, sell_row], "algo_orders": []}
    return (buy, sell), raw


def test_grid_restores_buy_and_partial_reduce_together(baseline):
    owned, raw = baseline
    state = verify_usdm_grid_startup(SYMBOL, Decimal("0.15"), owned, **raw)
    assert state.open_client_order_ids == ("leo-buy", "leo-sell")
    assert state.reserved_reduction_quantity == state.quantity == Decimal("0.15")


def test_grid_accepts_empty_symbol_response_when_known_to_be_flat():
    result = verify_usdm_grid_startup(SYMBOL, Decimal(0), (), mode={"dualSidePosition": False},
                                     positions=[], open_orders=[], algo_orders=[])
    assert not result.open_client_order_ids and result.quantity == 0


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ({"mode": {"dualSidePosition": True}}, "confirmed one-way"),
        ({"open_orders": []}, "open-order ownership"),
        ({"algo_orders": [{"symbol": SYMBOL}]}, "conditional orders"),
    ],
)
def test_grid_rejects_mismatched_symbol_state(baseline, fault, message):
    owned, raw = baseline
    with pytest.raises(UsdMObservationError, match=message):
        verify_usdm_grid_startup(SYMBOL, Decimal("0.15"), owned, **{**raw, **fault})


@pytest.mark.parametrize(("fault", "message"), [(None, None), ("clock", "changed during"),
                                                ("mode", "confirmed one-way")])
@pytest.mark.parametrize("use_account_config", [False, True])
def test_signed_reader_checks_stability_and_scope(monkeypatch, baseline, fault, message, use_account_config):
    owned, expected = baseline

    class Exchange:
        urls = {"api": {"fapiPrivate": "https://fapi.binance.com/fapi/v1",
                        "fapiPrivateV2": "https://fapi.binance.com/fapi/v2",
                        "fapiPrivateV3": "https://fapi.binance.com/fapi/v3"}}

        def __init__(self):
            self.mode_reads = 0
            self.account_reads = 0

        def fapiprivate_get_positionside_dual(self):
            self.mode_reads += 1
            return {"dualSidePosition": fault == "mode" and self.mode_reads == 2}

        def fapiprivate_get_accountconfig(self):
            self.account_reads += 1
            return {"dualSidePosition": fault == "mode" and self.account_reads == 2}

        def fapiprivatev3_get_positionrisk(self, query):
            assert query == {"symbol": SYMBOL}
            row = expected["positions"][0]
            observed = self.mode_reads + self.account_reads
            return [{**row, "updateTime": row["updateTime"] + (observed == 2 and fault == "clock")}]

        def fapiprivate_get_openorders(self, query):
            assert query == {"symbol": SYMBOL}
            return expected["open_orders"]

        def fapiprivate_get_openalgoorders(self, query):
            assert query == {"symbol": SYMBOL}
            return expected["algo_orders"]

    exchange = Exchange()
    monkeypatch.setattr(sdk, "_exchange", lambda config: exchange)
    config = sdk.BinanceConfig(profile="live-readonly", market_type="usdm", api_key="test", api_secret="test")
    options = {"use_account_config_for_mode": use_account_config}
    if message:
        with pytest.raises(UsdMObservationError, match=message):
            sdk.read_usdm_grid_startup(config, SYMBOL, Decimal("0.15"), owned, **options)
    else:
        assert sdk.read_usdm_grid_startup(config, SYMBOL, Decimal("0.15"), owned, **options).quantity == Decimal("0.15")
    assert (exchange.mode_reads, exchange.account_reads) == ((0, 2) if use_account_config else (2, 0))


@pytest.mark.parametrize(
    ("account_change", "symbol_change", "second_maximum", "message"),
    [
        ({}, {}, None, None),
        ({"multiAssetsMargin": True}, {}, None, "single-asset"),
        ({"canTrade": False}, {}, None, "trading permission"),
        ({}, {"leverage": 15}, None, "16x leverage"),
        ({}, {"marginType": "ISOLATED"}, None, "CROSSED margin"),
        ({}, {"symbol": "ETHUSDT"}, None, "different symbol"),
        ({}, {"maxNotionalValue": "0"}, None, "no notional allowance"),
        ({}, {}, "9000", "changed during"),
    ],
)
def test_flat_startup_reads_signed_account_and_symbol_settings(
    monkeypatch, account_change, symbol_change, second_maximum, message,
):
    class Exchange:
        urls = {"api": {"fapiPrivate": "https://demo-fapi.binance.com/fapi/v1",
                        "fapiPrivateV2": "https://demo-fapi.binance.com/fapi/v2",
                        "fapiPrivateV3": "https://demo-fapi.binance.com/fapi/v3"}}

        def __init__(self):
            self.symbol_reads = 0

        def fapiprivate_get_positionside_dual(self):
            return {"dualSidePosition": False}

        def fapiprivatev3_get_positionrisk(self, query):
            assert query == {"symbol": SYMBOL}
            return []

        fapiprivate_get_openorders = fapiprivatev3_get_positionrisk
        fapiprivate_get_openalgoorders = fapiprivatev3_get_positionrisk

        def fapiprivate_get_accountconfig(self):
            return {"dualSidePosition": False, "canTrade": True, "multiAssetsMargin": False,
                    "updateTime": 0, **account_change}

        def fapiprivate_get_symbolconfig(self, query):
            assert query == {"symbol": SYMBOL}
            self.symbol_reads += 1
            maximum = second_maximum if self.symbol_reads == 2 and second_maximum is not None else "10000"
            return [{"symbol": SYMBOL, "leverage": 16, "marginType": "CROSSED",
                     "maxNotionalValue": maximum, **symbol_change}]

    exchange = Exchange()
    monkeypatch.setattr(sdk, "_exchange", lambda config: exchange)
    config = sdk.BinanceConfig(profile="paper", market_type="usdm", api_key="test", api_secret="test")
    requirements = UsdMGridAccountRequirements(leverage=16, margin_type="CROSSED")
    if message:
        with pytest.raises(UsdMObservationError, match=message):
            sdk.read_usdm_grid_startup(config, SYMBOL, Decimal(0), (), account_requirements=requirements)
    else:
        verified = sdk.read_usdm_grid_startup(config, SYMBOL, Decimal(0), (), account_requirements=requirements)
        assert verified.quantity == 0 and verified.max_notional_value == Decimal("10000")
        assert exchange.symbol_reads == 2
