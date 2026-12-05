"""Recover the native Leo grid anchors from owned entry intents and fills."""

from decimal import Decimal

from leo_partial_signal_engine import DEPTH, GAP, LOT, TICK, SignalEngine, round_to


SYMBOL, SIDE = "HYPE-USDT", "LONG"
ZERO = Decimal(0)
SIZE_STEP = Decimal(LOT)


def amount(fill):
    return Decimal(str(fill["signed_quantity"])).quantize(SIZE_STEP)


def restore(fills, orders, held):
    if not fills or fills[0]["action"] != "open" or any(amount(fill) <= ZERO for fill in fills):
        raise ValueError("Missing or ambiguous opening fills")
    if sum(map(amount, fills), ZERO) != held:
        raise ValueError("Own fill receipts do not reconcile to the held quantity")
    buys = list(dict.fromkeys(fill["tape_order_id"] for fill in fills))
    if any(order_id not in orders for order_id in buys) or len(buys) > DEPTH:
        raise ValueError("Own entry order receipts are incomplete")
    root = orders[buys[0]]
    anchor = Decimal(str(root["limit_price"]))
    for depth, order_id in enumerate(buys):
        received = orders[order_id]
        expected = round_to(anchor * (1 - Decimal(GAP) * depth), Decimal(TICK))
        if Decimal(str(received["limit_price"])) != expected:
            raise ValueError("Entry orders do not identify a unique consecutive grid")
    if any(orders[fill["tape_order_id"]]["sequence"] >= fill["sequence"] for fill in fills):
        raise ValueError("A fill lacks a prior own order receipt")
    engine = SignalEngine()
    engine.symbol = SYMBOL
    engine.root_limit = engine.root_price = anchor
    engine.first_amount = Decimal(str(root["target_quantity"])) * anchor
    engine.depth = len(buys)
    engine.last_buy_order = buys[-1]
    return engine
