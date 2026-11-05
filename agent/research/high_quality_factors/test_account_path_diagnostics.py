"""Hand-calculated checks for descriptive account-path accounting."""
import math

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.account_path_diagnostics import describe_account_path


@pytest.fixture
def example():
    idx = pd.DatetimeIndex(["2023-12-28 21:00Z", "2023-12-29 21:00Z",
                            "2024-01-02 21:00Z", "2024-01-03 21:00Z"])
    daily = pd.DataFrame({"nav": [999.5, 1154.5, 1214.26, 1214.26],
                          "cash": [499.5, 499.5, 739.26, 739.26],
                          "receivables": [0.0, 5.0, 5.0, 5.0],
                          "stock_receivable_value": [0.0, 100.0, 110.0, 110.0],
                          "fees": [0.5, 0.0, 0.24, 0.0],
                          "traded_notional": [500.0, 0.0, 240.0, 0.0]}, index=idx)
    positions = pd.DataFrame({"A": [5.0, 5.0, 3.0, 3.0], "B": [0.0] * 4}, index=idx)
    prices = pd.DataFrame({"A": [100.0, 110.0, 120.0, 120.0], "B": [50.0, 50.0, 55.0, 55.0]}, index=idx)
    stock_claims = pd.DataFrame({"A": [0.0] * 4, "B": [0.0, 2.0, 2.0, 2.0]}, index=idx)
    orders = pd.DataFrame([
        {"date": idx[0], "id": "A", "requested_shares": 5.0, "filled_shares": 5.0,
         "price": 100.0, "fee": 0.5, "status": "filled"},
        {"date": idx[2], "id": "A", "requested_shares": -4.0, "filled_shares": -2.0,
         "price": 120.0, "fee": 0.24, "status": "partial"},
        {"date": idx[3], "id": "B", "requested_shares": 2.0, "filled_shares": 0.0,
         "price": None, "fee": 0.0, "status": "unfilled"},
    ])
    membership = pd.DataFrame("known_member", index=idx, columns=positions.columns)
    membership.loc[idx[0], "B"] = "unknown_membership"
    membership.loc[idx[1], "A"] = "known_after_close"
    tradability = pd.DataFrame("allowed", index=idx, columns=positions.columns)
    tradability.loc[idx[3], "B"] = "blocked"
    return {"daily": daily, "positions": positions, "closes": prices, "orders": orders,
            "stock_receivables": stock_claims, "initial_nav": 1000.0,
            "membership_reasons": membership, "tradability_reasons": tradability,
            "signal_dates": [idx[0], idx[1]]}


def test_hand_calculated_cash_claims_turnover_and_same_path_fee_contribution(example):
    result = describe_account_path(**example)
    assert result["status"] == "DESCRIPTIVE_ONLY"
    days = result["daily"]
    assert days[0]["turnover"] == pytest.approx(500 / 1000)
    assert days[2]["turnover"] == pytest.approx(240 / 1154.5)
    assert days[0]["net_return"] == pytest.approx(-0.5 / 1000)
    assert days[0]["same_path_before_recorded_fees_return"] == pytest.approx(0)
    assert days[2]["same_path_before_recorded_fees_return"] == pytest.approx(60 / 1154.5)
    assert days[1]["exposures"]["invested_holdings"] == pytest.approx(550 / 1154.5)
    assert days[1]["exposures"]["cash"] == pytest.approx(499.5 / 1154.5)
    assert days[1]["exposures"]["cash_receivables"] == pytest.approx(5 / 1154.5)
    assert days[1]["exposures"]["stock_receivables"] == pytest.approx(100 / 1154.5)
    assert sum(days[1]["exposures"].values()) == pytest.approx(1)
    assert result["period"]["turnover_sum"] == pytest.approx(0.5 + 240 / 1154.5)
    assert result["period"]["net_return"] == pytest.approx(1214.26 / 1000 - 1)
    assert result["period"]["same_path_before_recorded_fees_pnl"] == pytest.approx(215.0)
    assert result["period"]["same_path_before_recorded_fees_contribution_rate"] == pytest.approx(215 / 1000)
    assert result["years"]["2024"]["net_return"] == pytest.approx(1214.26 / 1154.5 - 1)
    assert result["years"]["2024"]["same_path_before_recorded_fees_contribution_rate"] == pytest.approx(60 / 1154.5)
    assert result["orders"]["status_counts"] == {"filled": 1, "partial": 1, "unfilled": 1}
    assert result["coverage"]["membership"]["reason_counts"] == {
        "known_member": 2, "unknown_membership": 1, "known_after_close": 1}
    assert result["coverage"]["order_tradability"]["status_and_reason_counts"] == {
        "filled|allowed": 1, "partial|allowed": 1, "unfilled|blocked": 1}


def test_missing_stock_price_does_not_silently_remove_receivable(example):
    example["closes"].iloc[1, 1] = np.nan
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["daily"][1]["exposures"] is None
    assert result["period"]["mean_daily_exposures"] is None
    assert result["period"]["net_return"] == pytest.approx(0.21426)


def test_missing_orders_cannot_be_claimed_as_zero_turnover_or_zero_fees(example):
    example["orders"] = None
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["period"]["turnover_sum"] is None
    assert result["period"]["same_path_before_recorded_fees_pnl"] is None
    assert result["period"]["same_path_before_recorded_fees_contribution_rate"] is None
    assert result["daily"][1]["turnover"] is None
    assert result["orders"]["status"] == "UNKNOWN"


def test_mismatched_fee_and_notional_fail_closed_in_affected_session(example):
    example["daily"].iloc[2, example["daily"].columns.get_loc("fees")] = 0.10
    result = describe_account_path(**example)
    assert result["daily"][2]["order_reconciliation"] == "UNKNOWN"
    assert result["daily"][2]["turnover"] is None
    assert result["daily"][2]["same_path_before_recorded_fees_return"] is None
    assert result["orders"]["status"] == "UNKNOWN"
    assert result["coverage"]["order_tradability"]["status"] == "UNKNOWN"


def test_unrecognized_reason_or_missing_coverage_is_unknown(example):
    example["membership_reasons"].iloc[0, 0] = True
    example["tradability_reasons"] = None
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["coverage"]["membership"]["status"] == "UNKNOWN"
    assert result["coverage"]["order_tradability"]["status"] == "UNKNOWN"


def test_fill_contradicting_tradability_is_unknown(example):
    example["tradability_reasons"].iloc[0, 0] = "blocked"
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["coverage"]["order_tradability"]["status"] == "UNKNOWN"
    assert "conflicts" in result["coverage"]["order_tradability"]["reason"]


def test_unfilled_allowed_needs_positive_observed_open(example):
    example["tradability_reasons"].iloc[3, 1] = "allowed"
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["coverage"]["order_tradability"]["status"] == "UNKNOWN"
    example["orders"].loc[2, "price"] = 55.0
    assert describe_account_path(**example)["status"] == "DESCRIPTIVE_ONLY"


def test_unfilled_blocked_cannot_have_masked_open_price(example):
    example["orders"].loc[2, "price"] = 55.0
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["coverage"]["order_tradability"]["status"] == "UNKNOWN"


def test_cancelled_event_can_have_allowed_status_without_open_price(example):
    example["orders"].loc[2, "status"] = "cancelled_event"
    example["tradability_reasons"].iloc[3, 1] = "allowed"
    result = describe_account_path(**example)
    assert result["status"] == "DESCRIPTIVE_ONLY"
    assert result["coverage"]["order_tradability"]["status_and_reason_counts"]["cancelled_event|allowed"] == 1


def test_cancelled_event_with_price_is_invalid(example):
    example["orders"].loc[2, "status"] = "cancelled_event"
    example["orders"].loc[2, "price"] = 55.0
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["orders"]["status"] == "UNKNOWN"


@pytest.mark.parametrize("bad_price", [True, -1.0, "not-a-price"])
def test_unfilled_invalid_price_is_not_a_missing_price(example, bad_price):
    example["orders"]["price"] = example["orders"]["price"].astype(object)
    example["orders"].loc[2, "price"] = bad_price
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert result["orders"]["status"] == "UNKNOWN"


def test_boolean_and_complex_prices_are_not_exposure_values(example):
    example["closes"] = example["closes"].astype(object)
    example["closes"].iloc[0, 0] = True
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert all(row["exposures"] is None for row in result["daily"])
    example["closes"].iloc[0, 0] = complex(100, 2)
    assert describe_account_path(**example)["status"] == "UNKNOWN"


def test_missing_nav_does_not_bridge_a_return_across_a_gap(example):
    example["daily"].iloc[1, example["daily"].columns.get_loc("nav")] = np.nan
    result = describe_account_path(**example)
    assert result["daily"][1]["net_return"] is None
    assert result["daily"][2]["net_return"] is None
    assert result["period"]["status"] == "UNKNOWN"
    assert not any(math.isnan(r["net_return"]) for r in result["daily"] if r["net_return"] is not None)


@pytest.mark.parametrize("bad_id", [np.nan, "", " ", 123])
def test_missing_or_invalid_security_identifier_is_unknown(example, bad_id):
    for name in ("positions", "closes", "stock_receivables", "membership_reasons", "tradability_reasons"):
        example[name].columns = ["A", bad_id]
    example["orders"].loc[2, "id"] = bad_id
    result = describe_account_path(**example)
    assert result["status"] == "UNKNOWN"
    assert "position panel" in result["reason"]


def _high_price_tiny_quantity(requested, filled, status):
    index = pd.DatetimeIndex(["2024-01-02 16:00"], tz="America/New_York")
    panel = lambda value: pd.DataFrame({"X": [value]}, index=index)
    price = 1e16
    notional = filled * price
    fee = notional * .001
    daily = pd.DataFrame([{"nav": 1e6 - fee, "cash": 1e6 - notional - fee,
                           "receivables": 0., "stock_receivable_value": 0.,
                           "fees": fee, "traded_notional": notional}], index=index)
    orders = pd.DataFrame([{"date": index[0], "id": "X", "requested_shares": requested,
                            "filled_shares": filled, "price": price, "fee": fee, "status": status}])
    return describe_account_path(daily, panel(filled), panel(price), orders, panel(0.), initial_nav=1e6,
                                 membership_reasons=panel("known_member"), tradability_reasons=panel("allowed"),
                                 signal_dates=[index[0]])


@pytest.mark.parametrize("filled,status", [(1e-12, "filled"), (5e-13, "partial"), (0., "unfilled")])
def test_high_price_small_share_quantities_preserve_actual_status(filled, status):
    result = _high_price_tiny_quantity(1e-12, filled, status)
    assert result["status"] == "DESCRIPTIVE_ONLY"
    assert result["orders"]["status_counts"] == {status: 1}
    assert result["daily"][0]["turnover"] == pytest.approx(filled * 1e16 / 1e6)


@pytest.mark.parametrize("filled,status", [(5e-11, "filled"), (0., "filled"),
                                           (1e-12, "partial"), (5e-13, "filled")])
def test_high_price_small_share_forged_fill_or_status_is_unknown(filled, status):
    result = _high_price_tiny_quantity(1e-12, filled, status)
    assert result["status"] == "UNKNOWN"
    assert result["orders"]["status"] == "UNKNOWN"
    assert result["daily"][0]["order_reconciliation"] == "UNKNOWN"


def test_small_equal_sign_fills_do_not_underflow_when_checking_signs():
    # Both positive quantities are representable, but their product is zero
    # in binary64. A sign test based on multiplication rejects a valid fill.
    assert 1e-200 * 5e-201 == 0
    from research.high_quality_factors.account_path_diagnostics import _order_daily
    index = pd.DatetimeIndex(["2024-01-02 16:00"], tz="America/New_York")
    orders = pd.DataFrame([{"date": index[0], "id": "X", "requested_shares": 1e-200,
                            "filled_shares": 5e-201, "price": 1e200,
                            "fee": .0005, "status": "partial"}])
    grouped, reason = _order_daily(orders, index, ["X"])
    assert reason is None and grouped[index[0]]["statuses"]["partial"] == 1
