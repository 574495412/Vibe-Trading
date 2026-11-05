"""Cross-component causality regression using synthetic prices and membership.

This test never reads the downloaded market data or treats synthetic results as
evidence of factor profitability. The shared fixture has the full validated
XNYS calendar, causal synthetic prices, and one synthetic corporate action.
"""

import pandas as pd

from research.high_quality_factors.research_runner import run_research_fixture
from research.high_quality_factors.test_research_runner import generated_inputs


def test_future_input_changes_cannot_change_either_prior_account(generated_inputs):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    baseline = run_research_fixture(raw_open, raw_close, adjusted, membership, known_at,
                                    session_opens, corporate_actions=actions,
                                    trade_status=trade_status, trade_status_known_at=trade_known_at)
    cut = pd.Timestamp("2020-06-01 20:00:00+00:00")
    later = raw_close.index >= cut
    new_open, new_close, new_adjusted, new_membership = (
        raw_open.copy(), raw_close.copy(), adjusted.copy(), membership.copy()
    )
    for prices in (new_open, new_close, new_adjusted):
        prices.loc[later, "A"] *= 1.5
    new_membership.loc[later, "B"] = False
    new_trade_status = trade_status.copy()
    new_trade_status.loc[later, "A"] = "blocked"
    revised = run_research_fixture(new_open, new_close, new_adjusted, new_membership,
                                   known_at, session_opens, corporate_actions=actions,
                                   trade_status=new_trade_status, trade_status_known_at=trade_known_at)

    assert baseline.input_sha256["raw_open"] != revised.input_sha256["raw_open"]
    assert baseline.input_sha256["membership"] != revised.input_sha256["membership"]
    assert baseline.input_sha256["trade_status"] != revised.input_sha256["trade_status"]
    assert baseline.evaluation.status == revised.evaluation.status == "UNKNOWN"
    pd.testing.assert_frame_equal(baseline.scores.loc[baseline.scores.index < cut],
                                  revised.scores.loc[revised.scores.index < cut])
    pd.testing.assert_frame_equal(baseline.tradability_reasons.loc[baseline.scores.index < cut],
                                  revised.tradability_reasons.loc[revised.scores.index < cut])
    for name in ("candidate", "benchmark"):
        original_account, revised_account = getattr(baseline, name), getattr(revised, name)
        for field in ("daily", "positions"):
            left, right = getattr(original_account, field), getattr(revised_account, field)
            pd.testing.assert_frame_equal(left.loc[left.index < cut], right.loc[right.index < cut])
        left_orders = original_account.orders.loc[original_account.orders["date"] < cut]
        right_orders = revised_account.orders.loc[revised_account.orders["date"] < cut]
        pd.testing.assert_frame_equal(left_orders.reset_index(drop=True), right_orders.reset_index(drop=True))
        assert {date: choice for date, choice in original_account.selections.items() if date < cut} == {
            date: choice for date, choice in revised_account.selections.items() if date < cut
        }
