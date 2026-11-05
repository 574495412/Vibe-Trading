"""Independent blocked/unknown execution checks on synthetic accounts only."""

from dataclasses import replace

import pandas as pd
import pytest

from research.high_quality_factors.research_runner import (
    run_research_fixture, safe_run_research_fixture, summarize_research_run,
)
from research.high_quality_factors.test_research_runner import generated_inputs


@pytest.fixture(scope="module")
def cases(generated_inputs):
    raw_open, raw_close, adjusted, member, known, opens, actions, _, _, status, status_known = generated_inputs
    status = status.copy()
    status.loc[:, :] = "allowed"
    idx = raw_close.index
    signal = idx[idx.tz_convert("America/New_York").date == pd.Timestamp("2005-02-28").date()][0]
    execution = idx[idx.get_loc(signal) + 1]
    args = (raw_open, raw_close, adjusted, member, known, opens)
    results = {}
    for state in ("allowed", "blocked", "unknown"):
        changed = status.copy()
        changed.loc[execution, "B"] = state
        results[state] = run_research_fixture(
            *args, corporate_actions=actions, trade_status=changed,
            trade_status_known_at=status_known,
        )
    return args, actions, status_known, signal, execution, results


@pytest.mark.parametrize("state,reason", [("blocked", "blocked"), ("unknown", "status_unknown")])
def test_open_status_does_not_rewrite_precommitted_sell_or_prior_account(cases, state, reason):
    args, _, _, signal, execution, results = cases
    base, altered = results["allowed"], results[state]
    assert base.candidate.positions.at[signal, "B"] > 0
    assert base.candidate.selections[signal] == altered.candidate.selections[signal] == ("C",)
    pd.testing.assert_series_equal(base.scores.loc[signal], altered.scores.loc[signal])
    for name in ("candidate", "benchmark"):
        before, after = getattr(base, name), getattr(altered, name)
        left = before.orders.loc[before.orders.date == execution].set_index("id").sort_index()
        right = after.orders.loc[after.orders.date == execution].set_index("id").sort_index()
        pd.testing.assert_series_equal(left.requested_shares, right.requested_shares)
        assert left.loc["B", "filled_shares"] < 0
        assert right.loc["B", "status"] == "unfilled"
        assert right.loc["B", "filled_shares"] == right.loc["B", "fee"] == 0
        for field in ("daily", "positions"):
            x, y = getattr(before, field), getattr(after, field)
            pd.testing.assert_frame_equal(x.loc[x.index < execution], y.loc[y.index < execution])
    assert altered.tradability_reasons.at[execution, "B"] == reason
    assert pd.isna(altered.execution_open.at[execution, "B"])
    assert altered.evaluation.status == "UNKNOWN"


def test_replacing_masked_open_is_detected(cases):
    args, _, _, _, execution, results = cases
    run = results["blocked"]
    changed = run.execution_open.copy()
    changed.at[execution, "B"] = args[0].at[execution, "B"]
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(replace(run, execution_open=changed))


def test_missing_status_fails_closed_with_unknown_receipt(cases):
    args, actions, status_known, _, _, _ = cases
    receipt = safe_run_research_fixture(
        *args, corporate_actions=actions, trade_status=None,
        trade_status_known_at=status_known,
    )
    assert receipt["status"] == "UNKNOWN"
    assert receipt["outcome"] == "failed"
    assert "trade_status" in receipt["failure"]["message"]
