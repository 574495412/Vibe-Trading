import json
from decimal import Decimal

import pytest

from research.binance_quant_leaders_20261202_v1.leo_binance_order_preflight import audit, order_fields


FILTERS = {
    "PRICE_FILTER": {"tickSize": "0.001", "minPrice": "0.001", "maxPrice": "1000"},
    "LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01", "maxQty": "100"},
    "MIN_NOTIONAL": {"notional": "5"},
}


def submission(order_id, side, quantity):
    return {
        "event_type": "tape_order_submitted", "tape_order_id": order_id,
        "symbol": "HYPE-USDT", "position_side": "LONG", "side": side,
        "order_role": "resting_reduction" if side == "sell" else None,
        "limit_price": "63.123", "quantity": quantity,
    }


@pytest.mark.parametrize(
    ("mode", "position", "reserved", "expected"),
    [
        ("hedge", "0.09", "0", "requires Binance one-way"),
        ("one_way", "0.04", "0.03", "exceeds current long"),
    ],
)
def test_small_reduction_requires_unreserved_long(mode, position, reserved, expected):
    with pytest.raises(ValueError, match=expected):
        order_fields(submission(1, "sell", "0.02"), FILTERS, "test", position_mode=mode,
                     position=Decimal(position), reserved=Decimal(reserved))


def test_minimum_notional_applies_only_to_opening_order():
    account = {"position_mode": "one_way", "position": Decimal("0.02"), "reserved": Decimal(0)}
    fields, below_minimum = order_fields(submission(1, "sell", "0.02"), FILTERS, "test", **account)
    assert below_minimum
    assert fields["positionSide"] == "BOTH"
    assert fields["reduceOnly"] == "true"
    assert order_fields(submission(1, "sell", "0.02"), FILTERS, "test", **account)[0] == fields
    with pytest.raises(ValueError, match="Opening order is below minimum"):
        order_fields(submission(2, "buy", "0.02"), FILTERS, "test", **account)


@pytest.mark.parametrize("cancel_first", [False, True])
def test_replacement_reserves_remaining_quantity_until_terminal_cancel(tmp_path, cancel_first):
    ledger = tmp_path / "native.jsonl"
    opening_fill = {
        "event_type": "market_fill", "tape_order_id": 1,
        "signed_quantity": 0.33000000000000007, "tape_order_remaining_quantity": 0,
    }
    reduction_fill = {
        "event_type": "market_fill", "tape_order_id": 2,
        "signed_quantity": "-0.01", "tape_order_remaining_quantity": "0.32",
    }
    cancel = {"event_type": "tape_order_cancelled", "tape_order_id": 2, "reason": "strategy"}
    replacement = submission(3, "sell", "0.32")
    events = [submission(1, "buy", "0.33"), opening_fill, submission(2, "sell", "0.33"), reduction_fill]
    events.extend([cancel, replacement] if cancel_first else [replacement, cancel])
    ledger.write_text("".join(json.dumps(dict(row, sequence=i)) + "\n" for i, row in enumerate(events)))

    result = audit(ledger, FILTERS, "test")

    assert result["local_inventory_and_order_fields_ok"] == cancel_first
    assert result["counts"]["partial_fill_events"] == 1
    assert result["reserved_reductions_hype"] == "0.32"
    if not cancel_first:
        assert result["violations"][0]["order"] == 3
