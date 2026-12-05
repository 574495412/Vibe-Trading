"""Admit Leo's original 13-layer grid only when the shared wallet can fund it."""

from decimal import Decimal

from leo_partial_signal_engine import DEPTH, TICK, SignalEngine, grid_layer, round_to


LEVERAGE = 16
MINIMUM_FEE_BUFFER = Decimal("0.0005")
ZERO = Decimal(0)


def grid_cash_cost(root_price, root_quantity, fee_rate):
    """Peak initial margin, modeled floating loss and round-trip fees at the buy levels."""
    quantity = cost = worst = ZERO
    first_notional = root_quantity * root_price
    for level in range(DEPTH):
        price, increment = grid_layer(root_price, first_notional, level)
        quantity += increment
        cost += price * increment
        marked_value = price * quantity
        loss = max(ZERO, cost - marked_value)
        worst = max(worst, cost / LEVERAGE + loss + (cost + marked_value) * fee_rate)
    return worst


class BudgetedLeoSignalEngine(SignalEngine):
    def __init__(self, cash_budget, fee_rate, minimum_notional):
        super().__init__()
        self.cash_budget = cash_budget
        self.fee_rate = max(fee_rate, MINIMUM_FEE_BUFFER)
        self.minimum_notional = minimum_notional

    def root_size(self, size, price, state, minute):
        tick = Decimal(TICK)
        root = round_to(price, tick)
        amendment = root - tick
        if amendment <= 0 or size * amendment < self.minimum_notional:
            return ZERO
        cash = self.cash_budget()
        if not isinstance(cash, Decimal) or not cash.is_finite() or cash <= 0:
            return ZERO
        required = max(
            grid_cash_cost(root, size, self.fee_rate),
            grid_cash_cost(amendment, size, self.fee_rate),
        )
        return size if required <= cash else ZERO
