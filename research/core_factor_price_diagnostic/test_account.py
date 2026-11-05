"""Cash and position invariants for conditional account arithmetic."""

import numpy as np
import pandas as pd
import pytest

from research.core_factor_price_diagnostic.account import holdings, observed_funding_flow, trade


def test_long_short_trade_and_liquidation_conserve_cash_after_cost():
    cash = 100.0
    prices = np.array([10.0, 20.0])
    cash, qty, delta, cost, before = trade(cash, np.zeros(2), prices, np.array([0.5, -0.5]), rate=0.001)
    post = 100 / 1.001
    assert before == 100
    np.testing.assert_allclose(qty, [post * 0.5 / 10, -post * 0.5 / 20])
    assert cost == pytest.approx(post * 0.001)
    assert cash + np.dot(qty, prices) == pytest.approx(post)
    moved = np.array([12.0, 18.0])
    cash, qty, delta, cost, before = trade(cash, qty, moved, np.zeros(2), rate=0.001)
    assert before == pytest.approx(1.15 * post)
    assert cost == pytest.approx(0.00105 * post)
    assert cash == pytest.approx(1.14895 * post)
    assert not qty.any()


def test_full_long_target_does_not_borrow_transaction_cost():
    cash, quantity, _, _, before = trade(100.0, np.zeros(2), np.array([10.0, 20.0]),
                                        np.array([0.5, 0.5]), rate=0.001)
    assert cash >= -1e-12
    assert cash + np.dot(quantity, [10.0, 20.0]) == pytest.approx(before / 1.001)


def test_holdings_are_disjoint_and_deterministic():
    scores = pd.Series(1.0, index=[f"S{i:02}" for i in range(25)])
    weights = holdings(scores, "long_short")
    assert list(weights[weights > 0].index) == ["S00", "S01", "S02", "S03", "S04"]
    assert list(weights[weights < 0].index) == ["S20", "S21", "S22", "S23", "S24"]
    assert weights.sum() == pytest.approx(0)
    assert weights.abs().sum() == pytest.approx(1)
    scores.iloc[1] = np.nan
    with pytest.raises(ValueError, match="unknown"):
        holdings(scores, "long")


def test_observed_funding_uses_signed_positions_without_claiming_completeness():
    qty = np.array([2.0, -3.0, 4.0])
    observed = np.array([0.2, 0.1, np.nan])
    assert observed_funding_flow(qty, observed) == pytest.approx(-0.1)
