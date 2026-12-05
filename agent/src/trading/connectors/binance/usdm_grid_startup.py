"""Check a one-way long grid against the orders and inventory recorded locally."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from src.trading.connectors.binance.usdm import UsdMObservationError
from src.trading.connectors.binance.usdm_order_recovery import (
    nonnegative_decimal,
    reconcile_usdm_limit_order,
)


@dataclass(frozen=True)
class UsdMOwnedLimitOrder:
    intent: Mapping[str, str]
    broker_order_id: int
    reconciled_fill_quantity: Decimal


@dataclass(frozen=True)
class UsdMGridAccountRequirements:
    leverage: int
    margin_type: str


class UsdMGridMarginModeError(UsdMObservationError):
    """The exchange has not confirmed the required collateral settings."""


@dataclass(frozen=True)
class UsdMGridStartup:
    symbol: str
    quantity: Decimal
    entry_price: Decimal
    reserved_reduction_quantity: Decimal
    open_client_order_ids: tuple[str, ...]
    max_notional_value: Decimal | None = None


def verify_usdm_grid_account(
    symbol: str, requirements: UsdMGridAccountRequirements, account: object, symbol_config: object,
) -> tuple[Decimal, int]:
    """Check the signed risk settings even when the position endpoint is empty."""
    if not isinstance(account, Mapping) or account.get("canTrade") is not True:
        raise UsdMObservationError("USD-M grid requires confirmed account trading permission")
    if account.get("multiAssetsMargin") is not False or account.get("dualSidePosition") is not False:
        raise UsdMObservationError("USD-M grid requires single-asset and one-way account modes")
    update_time = account.get("updateTime")
    if type(update_time) is not int or update_time < 0:
        raise UsdMObservationError("USD-M grid account configuration has an invalid update clock")
    if not isinstance(symbol_config, list) or len(symbol_config) != 1:
        raise UsdMObservationError("Expected one USD-M grid symbol configuration")
    row = symbol_config[0]
    if not isinstance(row, Mapping) or row.get("symbol") != symbol:
        raise UsdMObservationError("USD-M grid symbol configuration belongs to a different symbol")
    if type(row.get("leverage")) is not int or row["leverage"] != requirements.leverage:
        raise UsdMObservationError(f"USD-M grid requires {requirements.leverage}x leverage")
    if row.get("marginType") != requirements.margin_type:
        raise UsdMGridMarginModeError(f"USD-M grid requires {requirements.margin_type} margin mode")
    if requirements.margin_type == "ISOLATED" and row.get("isAutoAddMargin") is not False:
        raise UsdMGridMarginModeError("USD-M isolated grid requires confirmed automatic margin addition disabled")
    maximum = nonnegative_decimal(row.get("maxNotionalValue"))
    if maximum == 0:
        raise UsdMObservationError("USD-M grid symbol has no notional allowance")
    return maximum, update_time


def verify_usdm_grid_startup(
    symbol: str,
    expected_quantity: Decimal,
    owned_orders: Sequence[UsdMOwnedLimitOrder],
    *,
    mode: object,
    positions: object,
    open_orders: object,
    algo_orders: object,
) -> UsdMGridStartup:
    """Use one symbol's readback to verify exact ownership before resuming."""
    if not isinstance(mode, Mapping) or mode.get("dualSidePosition") is not False:
        raise UsdMObservationError("Grid startup requires confirmed one-way position mode")
    if not isinstance(positions, list) or len(positions) > 1:
        raise UsdMObservationError("Unexpected USD-M symbol position response")
    quantity = price = Decimal(0)
    if positions:
        position = positions[0]
        if (not isinstance(position, Mapping) or position.get("symbol") != symbol
                or position.get("positionSide") != "BOTH" or position.get("marginAsset") != "USDT"):
            raise UsdMObservationError("Expected a single USDT-margined one-way position")
        quantity = nonnegative_decimal(position.get("positionAmt"))
        price = nonnegative_decimal(position.get("entryPrice"))
        if bool(quantity) != bool(price):
            raise UsdMObservationError("USD-M quantity and entry price disagree")
    if quantity != nonnegative_decimal(expected_quantity):
        raise UsdMObservationError("USD-M inventory does not match reconciled fills")
    if not isinstance(algo_orders, list) or algo_orders:
        raise UsdMObservationError("Unexpected conditional orders on the grid symbol")

    if (not isinstance(open_orders, list)
            or any(not isinstance(row, Mapping) or not isinstance(row.get("clientOrderId"), str) for row in open_orders)):
        raise UsdMObservationError("Unexpected USD-M open-order response")
    remote = {row.get("clientOrderId"): row for row in open_orders}
    local = {order.intent.get("newClientOrderId"): order for order in owned_orders}
    if (None in remote or None in local or len(remote) != len(open_orders) or len(local) != len(owned_orders)
            or remote.keys() != local.keys()
            or len({order.broker_order_id for order in owned_orders}) != len(owned_orders)):
        raise UsdMObservationError("USD-M open-order ownership does not match the durable record")

    reserved = Decimal(0)
    for identity, order in local.items():
        fields = order.intent
        if (fields.get("symbol") != symbol
                or (fields.get("side"), fields.get("reduceOnly", "false")) not in {("BUY", "false"), ("SELL", "true")}):
            raise UsdMObservationError("Expected only long entries and reduce-only exits")
        result = reconcile_usdm_limit_order(fields, order.reconciled_fill_quantity, remote[identity],
                                            known_order_id=order.broker_order_id)
        if result.status not in {"NEW", "PARTIALLY_FILLED"} or result.unreconciled_fill_quantity:
            raise UsdMObservationError("USD-M working order has an unaudited fill or terminal status")
        reserved += result.remaining_reduction_reservation
    if reserved > quantity:
        raise UsdMObservationError("Working reduction quantities exceed the long inventory")
    return UsdMGridStartup(symbol, quantity, price, reserved, tuple(sorted(local)))
