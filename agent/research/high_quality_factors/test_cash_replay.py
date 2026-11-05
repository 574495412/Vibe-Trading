"""Deterministic accounting and causality checks; no market data is used."""

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import FEE_RATE, INITIAL_CASH, replay_cash_account


def fixture():
    dates = pd.DatetimeIndex(["2023-01-30", "2023-01-31", "2023-02-01", "2023-02-27", "2023-02-28", "2023-03-01"])
    ids = list("ABCDEFGHIJ")
    opens = pd.DataFrame(100.0, index=dates, columns=ids)
    closes = opens.copy()
    scores = pd.DataFrame(np.tile(np.arange(10, 0, -1), (len(dates), 1)), index=dates, columns=ids)
    eligible = pd.DataFrame(True, index=dates, columns=ids)
    return dates, opens, closes, scores, eligible


def run(opens, closes, scores, eligible, dates, **kwargs):
    return replay_cash_account(
        opens, closes, scores, eligible, [dates[1], dates[4]],
        confirmed_no_corporate_actions_or_delistings=True, **kwargs,
    )


def test_next_open_cash_fee_nav_and_missing_open_are_auditable():
    dates, opens, closes, scores, eligible = fixture()
    closes.loc[dates[2]:, "A"] = 110.0
    opens.at[dates[5], "A"] = 110.0
    opens.at[dates[5], "B"] = np.nan
    scores.at[dates[4], "B"] = 20.0
    result = run(opens, closes, scores, eligible, dates)
    assert result.selections == {dates[1]: ("A",), dates[4]: ("B",)}
    assert result.positions.loc[dates[1]].sum() == 0
    shares = INITIAL_CASH / (100 * (1 + FEE_RATE))
    assert result.positions.at[dates[2], "A"] == pytest.approx(shares)
    assert result.daily.at[dates[2], "cash"] == pytest.approx(0)
    assert result.daily.at[dates[2], "fees"] == pytest.approx(shares * 100 * FEE_RATE)
    assert result.daily.at[dates[2], "nav"] == pytest.approx(shares * 110)
    assert result.daily.at[dates[5], "cash"] == pytest.approx(shares * 110 * (1 - FEE_RATE))
    assert result.positions.loc[dates[5]].sum() == pytest.approx(0)
    expected_cash = [INITIAL_CASH, INITIAL_CASH, 0, 0, 0, shares * 110 * (1 - FEE_RATE)]
    expected_shares = [0, 0, shares, shares, shares, 0]
    expected_fees = [0, 0, shares * 100 * FEE_RATE, 0, 0, shares * 110 * FEE_RATE]
    expected_nav = [INITIAL_CASH, INITIAL_CASH, shares * 110, shares * 110,
                    shares * 110, shares * 110 * (1 - FEE_RATE)]
    assert result.daily["cash"].tolist() == pytest.approx(expected_cash, abs=1e-7)
    assert result.positions["A"].tolist() == pytest.approx(expected_shares)
    assert result.daily["fees"].tolist() == pytest.approx(expected_fees)
    assert result.daily["nav"].tolist() == pytest.approx(expected_nav)
    unfilled = result.orders[(result.orders["date"] == dates[5]) & (result.orders["id"] == "B")].iloc[0]
    assert unfilled["status"] == "unfilled" and unfilled["filled_shares"] == 0


def test_selection_does_not_use_future_open_or_close_and_ties_use_id():
    dates, opens, closes, scores, eligible = fixture()
    scores.loc[dates[1], ["A", "B"]] = 20
    baseline = run(opens, closes, scores, eligible, dates)
    opens.loc[dates[2]:, "A"] = 250
    closes.loc[dates[2]:, "A"] = 240
    changed = run(opens, closes, scores, eligible, dates)
    assert baseline.selections[dates[1]] == changed.selections[dates[1]] == ("A",)


@pytest.mark.parametrize("reason", ["one", "constant"])
def test_invalid_cross_section_keeps_existing_holdings(reason):
    dates, opens, closes, scores, eligible = fixture()
    if reason == "one":
        eligible.loc[dates[4], :] = False
        eligible.at[dates[4], "B"] = True
    else:
        scores.loc[dates[4], :] = 1
    result = run(opens, closes, scores, eligible, dates)
    assert result.selections[dates[4]] is None
    assert result.positions.at[dates[5], "A"] == result.positions.at[dates[4], "A"]
    assert not (result.orders["date"] == dates[5]).any()


def test_benchmark_holds_same_eligible_set_with_cash_constrained_fills():
    dates, opens, closes, scores, eligible = fixture()
    result = run(opens, closes, scores, eligible, dates, benchmark=True)
    assert len(result.selections[dates[1]]) == 10
    assert (result.positions.loc[dates[2]] > 0).all()
    assert (result.daily["cash"] >= -1e-7).all()
    assert result.daily.at[dates[2], "nav"] == pytest.approx(INITIAL_CASH - result.daily.at[dates[2], "fees"])
    assert result.positions.loc[dates[2]].max() == pytest.approx(result.positions.loc[dates[2]].min())
    reversed_ids = list(reversed(opens.columns))
    reordered = run(opens[reversed_ids], closes[reversed_ids], scores[reversed_ids], eligible[reversed_ids], dates, benchmark=True)
    pd.testing.assert_series_equal(
        result.positions.loc[dates[2]].sort_index(), reordered.positions.loc[dates[2]].sort_index()
    )


def test_order_size_is_precommitted_before_next_open():
    dates, opens, closes, scores, eligible = fixture()
    original = run(opens, closes, scores, eligible, dates)
    opens.at[dates[2], "A"] = 80
    changed = run(opens, closes, scores, eligible, dates)
    original_order = original.orders.iloc[0]
    changed_order = changed.orders.iloc[0]
    assert original_order["requested_shares"] == changed_order["requested_shares"] == INITIAL_CASH / 100
    assert changed_order["filled_shares"] > original_order["filled_shares"]
    assert changed.daily.at[dates[2], "cash"] > original.daily.at[dates[2], "cash"]


def test_missing_open_prevents_sale_and_does_not_finance_new_holding():
    dates, opens, closes, scores, eligible = fixture()
    scores.at[dates[4], "B"] = 20.0
    opens.at[dates[5], "A"] = np.nan
    result = run(opens, closes, scores, eligible, dates)
    assert result.positions.at[dates[5], "A"] == result.positions.at[dates[4], "A"]
    assert result.positions.at[dates[5], "B"] == pytest.approx(0)
    assert result.daily.at[dates[5], "cash"] >= -1e-7
    sale = result.orders[(result.orders["date"] == dates[5]) & (result.orders["id"] == "A")].iloc[0]
    assert sale["status"] == "unfilled"


def test_fail_closed_on_actions_and_missing_held_close():
    dates, opens, closes, scores, eligible = fixture()
    with pytest.raises(ValueError, match="corporate-action"):
        replay_cash_account(opens, closes, scores, eligible, [dates[1]], confirmed_no_corporate_actions_or_delistings=False)
    closes.at[dates[3], "A"] = np.nan
    with pytest.raises(ValueError, match="missing close for held"):
        run(opens, closes, scores, eligible, dates)


def test_rejects_non_month_end_and_bad_prices():
    dates, opens, closes, scores, eligible = fixture()
    with pytest.raises(ValueError, match="month-end"):
        replay_cash_account(opens, closes, scores, eligible, [dates[0]], confirmed_no_corporate_actions_or_delistings=True)
    opens.at[dates[2], "A"] = -1
    with pytest.raises(ValueError, match="positive"):
        run(opens, closes, scores, eligible, dates)
