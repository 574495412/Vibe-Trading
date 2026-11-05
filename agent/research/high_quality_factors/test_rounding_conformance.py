"""Independent summation order may differ by an immaterial floating-point ULP."""

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import replay_cash_account
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy


def example():
    names = list("JIHGFEDCBA")
    close_values = [16.665753263166632, 0.14976492254893797, 0.03372974159165275,
                    0.9457097861191354, 0.013237197583552357, 2.0320923067539622,
                    0.31159058160576675, 14.267517275698292, 0.572598664729618,
                    318.9774637908319]
    idx = pd.date_range("2004-01-01 16:00", "2005-02-01 16:00", freq="B", tz="America/New_York")
    t = np.arange(len(idx))
    adjusted = pd.DataFrame({name: 100 * np.exp(t * (i + 1) * .0001)
                             for i, name in enumerate(names)}, index=idx)
    closes = pd.DataFrame({name: [value] * len(idx) for name, value in zip(names, close_values)}, index=idx)
    opens = closes.copy()
    opens.loc[idx[-1]] = [value / 1.001 for value in close_values]
    member = pd.DataFrame(True, index=idx, columns=names, dtype="boolean")
    known = pd.DataFrame({name: idx - pd.Timedelta(minutes=1) for name in names}, index=idx)
    scores = momentum_252_21(adjusted, eligible=member)
    result = replay_cash_account(opens, closes, scores, member, [idx[-2]],
                                 confirmed_no_corporate_actions_or_delistings=True, benchmark=True)
    actions = pd.DataFrame(columns=["effective_date", "id", "kind", "value", "known_at",
                                    "pay_date", "pay_available_at", "currency"])
    return adjusted, opens, closes, member, known, scores, result, actions


def audit(inputs, result):
    adjusted, opens, closes, member, known, scores, _, actions = inputs
    return audit_strategy(adjusted, opens, closes, member, known, scores, result.daily,
                          result.positions, result.orders, result.selections, result.events,
                          actions, benchmark=True)


def test_one_ulp_independent_cost_summation_does_not_reject_valid_fills():
    inputs = example()
    result = inputs[6]
    assert set(result.orders.status) == {"filled"}
    # Reversed source and sorted execution orders sum to opposite sides of
    # the exact one-million-dollar cash limit by one floating-point ULP.
    assert audit(inputs, result)["strategy_conformance"] == "pass"


@pytest.mark.parametrize("corruption", ["false_status", "zero_filled", "material_fill"])
def test_rounding_tolerance_does_not_accept_false_status_or_material_difference(corruption):
    inputs = example()
    result = deepcopy(inputs[6])
    if corruption == "false_status":
        result.orders.loc[0, "status"] = "partial"
    elif corruption == "zero_filled":
        result.orders.loc[0, "filled_shares"] = 0.
        result.orders.loc[0, "fee"] = 0.
        result.orders.loc[0, "status"] = "filled"
    else:
        result.orders.loc[0, "filled_shares"] *= 1.0 - 5e-11
        result.orders.loc[0, "status"] = "partial"
    with pytest.raises(ValueError, match="order status|filled shares"):
        audit(inputs, result)
