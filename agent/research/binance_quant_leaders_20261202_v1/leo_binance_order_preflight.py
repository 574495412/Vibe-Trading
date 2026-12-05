"""Validate Binance one-way order fields against an existing native Leo ledger."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from src.trading.connectors.binance.usdm_order_recovery import reconcile_usdm_limit_order


SYMBOL = "HYPEUSDT"
NATIVE_SYMBOL = "HYPE-USDT"


@dataclass
class OpenOrder:
    fields: dict[str, str]
    remaining: Decimal


def leo_client_order_id(namespace, order_id):
    digest = hashlib.sha256(f"{namespace}:{order_id}".encode()).hexdigest()[:28]
    return f"leo-{digest}"


def order_fields(event, filters, namespace, *, position_mode, position, reserved):
    if position_mode != "one_way" or (event["symbol"], event["position_side"]) != (NATIVE_SYMBOL, "LONG"):
        raise ValueError("Leo preflight requires Binance one-way HYPEUSDT")
    side = event["side"]
    role = event.get("order_role")
    if (side, role) not in {("buy", None), ("sell", "resting_reduction")}:
        raise ValueError("Unexpected Leo order side or reduction role")
    reduction = side == "sell"
    price, quantity = (Decimal(str(event[name])) for name in ("limit_price", "quantity"))
    price_rule, lot = (filters[name] for name in ("PRICE_FILTER", "LOT_SIZE"))
    for name, value, rule, step_key, min_key, max_key in (
        ("price", price, price_rule, "tickSize", "minPrice", "maxPrice"),
        ("quantity", quantity, lot, "stepSize", "minQty", "maxQty"),
    ):
        if not value.is_finite() or not Decimal(rule[min_key]) <= value <= Decimal(rule[max_key]):
            raise ValueError(f"Invalid {name} bounds")
        if value % Decimal(rule[step_key]):
            raise ValueError(f"Invalid {name} increment")
    below_minimum = price * quantity < Decimal(filters["MIN_NOTIONAL"]["notional"])
    if reduction:
        if position < quantity + reserved:
            raise ValueError("Reduction exceeds current long less outstanding reductions")
    elif below_minimum:
        raise ValueError("Opening order is below minimum notional")
    return {
        "symbol": SYMBOL,
        "side": side.upper(),
        "positionSide": "BOTH",
        "type": "LIMIT",
        "price": format(price, "f"),
        "quantity": format(quantity, "f"),
        "newClientOrderId": leo_client_order_id(namespace, event["tape_order_id"]),
        **({"reduceOnly": "true"} if reduction else {}),
    }, below_minimum


def rehearse_interrupted_reduction(order, order_id, observed_remaining):
    """Shape readback fixtures using a real native partial fill."""
    fields = order.fields
    quantity = Decimal(fields["quantity"])
    previous, executed = quantity - order.remaining, quantity - observed_remaining
    missing = reconcile_usdm_limit_order(fields, previous, None, known_order_id=order_id)
    snapshot = {
        **{field: fields[field] for field in ("symbol", "positionSide", "side", "type", "price")},
        "orderId": order_id,
        "clientOrderId": fields["newClientOrderId"],
        "reduceOnly": True,
        "origQty": fields["quantity"],
        "executedQty": str(executed),
        "status": "PARTIALLY_FILLED",
    }
    partial = reconcile_usdm_limit_order(fields, executed, snapshot, known_order_id=order_id)
    cancellation = {**snapshot, "status": "CANCELED"}
    before_fill_audit = reconcile_usdm_limit_order(fields, previous, cancellation, known_order_id=order_id)
    after_fill_audit = reconcile_usdm_limit_order(fields, executed, cancellation, known_order_id=order_id)
    if (missing.can_release_order or missing.remaining_reduction_reservation != order.remaining
            or partial.can_release_order or partial.remaining_reduction_reservation != observed_remaining
            or before_fill_audit.can_release_order or before_fill_audit.unreconciled_fill_quantity != executed - previous
            or before_fill_audit.remaining_reduction_reservation != order.remaining
            or not after_fill_audit.can_release_order or after_fill_audit.remaining_reduction_reservation != 0):
        raise ValueError("Interrupted reduction blocked or released at an unexpected state")


def audit(ledger, filters, namespace, *, observe=None):
    counts, live, uses = Counter(), {}, {}
    filled = set()
    position = peak = Decimal(0)
    reserved = Decimal(0)
    step = Decimal(filters["LOT_SIZE"]["stepSize"]).normalize()

    def native_quantity(value):
        raw = Decimal(str(value))
        rounded = raw.quantize(step)
        if abs(raw - rounded) > Decimal("0.000000001") or rounded % step:
            raise ValueError("Native fill quantity is off the venue lot")
        return rounded

    samples = {}
    violations = []
    digest = hashlib.sha256()
    with ledger.open("rb") as stream:
        for line in stream:
            digest.update(line)
            event = json.loads(line)
            kind = event["event_type"]
            if kind not in {"tape_order_submitted", "market_fill", "tape_order_cancelled", "tape_order_expired"}:
                continue
            order_id = event.get("tape_order_id")
            if kind == "market_fill" and order_id is None and event.get("reason") == "end_of_backtest":
                if native_quantity(event["signed_quantity"]) != -position:
                    raise ValueError("Synthetic end-of-test close disagrees with outstanding inventory")
                counts["synthetic_terminal_close_excluded"] += 1
                continue
            try:
                if kind == "tape_order_submitted":
                    if type(order_id) is not int or order_id <= 0 or order_id in uses:
                        raise ValueError("Native order identifier is invalid or duplicated")
                    fields, below_minimum = order_fields(
                        event, filters, namespace, position_mode="one_way", position=position, reserved=reserved
                    )
                    quantity = Decimal(fields["quantity"])
                    live[order_id] = OpenOrder(fields, quantity)
                    uses[order_id] = fields["newClientOrderId"]
                    counts[f"mapped_{fields['side'].lower()}"] += 1
                    samples.setdefault("sub_minimum_reduction" if below_minimum else fields["side"].lower(), fields)
                    if "reduceOnly" in fields:
                        reserved += quantity
                    counts["sub_minimum_reductions"] += below_minimum
                    if observe is not None:
                        observe(event, position, live)
                    continue
                if kind == "tape_order_cancelled" and order_id in filled and event.get("reason") == "completed":
                    counts["already_filled_terminal_events"] += 1
                    continue
                order = live[order_id]
                is_reduction = "reduceOnly" in order.fields
                if kind == "market_fill":
                    fill = native_quantity(event["signed_quantity"])
                    remaining = native_quantity(event["tape_order_remaining_quantity"])
                    if not fill or (fill > 0) == is_reduction or remaining < 0 or remaining != order.remaining - abs(fill):
                        raise ValueError("Partial fill or reduction direction disagrees with the native order")
                    if is_reduction and remaining > 0:
                        rehearse_interrupted_reduction(order, order_id, remaining)
                        counts["partial_reduction_interruption_rehearsals"] += 1
                    position += fill
                    if is_reduction:
                        reserved -= abs(fill)
                    peak = max(peak, position)
                    counts["fill_events"] += 1
                    if remaining:
                        order.remaining = remaining
                        counts["partial_fill_events"] += 1
                    else:
                        del live[order_id]
                        filled.add(order_id)
                else:
                    del live[order_id]
                    if is_reduction:
                        reserved -= order.remaining
                    counts["terminal_cancellations_and_expiries"] += 1
                if not Decimal(0) <= reserved <= position:
                    raise ValueError("Outstanding reductions exceed the filled long position")
                if observe is not None:
                    observe(event, position, live)
            except (ValueError, KeyError) as error:
                violations.append({"sequence": event["sequence"], "order": order_id, "reason": str(error)})
                break
        if violations:
            for line in stream:
                digest.update(line)
    if len(set(uses.values())) != len(uses):
        raise ValueError("Mapped client order IDs collide")
    return {
        "ledger_sha256": digest.hexdigest(),
        "counts": counts,
        "peak_hype": str(peak),
        "position_before_synthetic_close_hype": str(position),
        "open_order_count": len(live),
        "reserved_reductions_hype": str(reserved),
        "local_inventory_and_order_fields_ok": not violations,
        "violations": violations,
        "sample_order_fields": samples,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    for arg in ("exchange_info", "prior_audit", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    snapshot = json.loads(args.exchange_info.read_bytes())["symbol_info"]
    if (snapshot["symbol"], snapshot["contractType"], snapshot["marginAsset"]) != (SYMBOL, "PERPETUAL", "USDT"):
        raise ValueError("Unexpected Binance symbol, product or margin asset")
    filters = {row["filterType"]: row for row in snapshot["filters"]}
    baseline = json.loads(args.prior_audit.read_bytes())
    if hashlib.sha256(args.exchange_info.read_bytes()).hexdigest() != baseline["exchange_info_sha256"]:
        raise ValueError("Symbol filters disagree with the prior audit")
    results = {}
    for source, prior in baseline["ledgers"].items():
        ledger = Path(source)
        result = audit(ledger, filters, namespace=prior["source_sha256"])
        if result["ledger_sha256"] != prior["source_sha256"]:
            raise ValueError(f"Native ledger changed since the prior audit: {ledger}")
        results[source] = result
    report = {"dry_run": True, "target_account_verified": False, "order_api_called": False,
              "recovery_readbacks": "synthetic response and cancellation from native partial-reduction sizes",
              "exchange_info_sha256": baseline["exchange_info_sha256"], "ledgers": results}
    with args.output.open("x") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    return 0 if all(result["local_inventory_and_order_fields_ok"] for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
