import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.rank_diagnostic import monthly_rank_ic


def _fixture():
    dates = pd.date_range("2021-12-01 16:00", "2022-03-31 16:00", freq="B", tz="America/New_York")
    ids = [f"S{i:02}" for i in range(31)]
    close = pd.DataFrame(100., index=dates, columns=ids)
    membership = pd.DataFrame(True, index=dates, columns=ids)
    scores = pd.DataFrame(np.tile(np.arange(31, dtype=float), (len(dates), 1)), index=dates, columns=ids)
    jan = dates.get_loc(pd.Timestamp("2022-01-31 16:00", tz=dates.tz))
    close.iloc[jan + 21] = np.arange(100., 131.)
    close.iloc[jan + 21, 0] = np.nan
    return close, membership, scores


def test_hand_computed_ic_purge_and_missing_future_censoring():
    close, membership, scores = _fixture()
    report = monthly_rank_ic(close, membership, scores)
    rows = report.per_date.set_index("date")
    december = rows.loc[pd.Timestamp("2021-12-31 16:00", tz=close.index.tz)]
    assert december.status == "purged_period_boundary"
    assert pd.isna(december.rank_ic) and pd.isna(december.missing_labels)
    january = rows.loc[pd.Timestamp("2022-01-31 16:00", tz=close.index.tz)]
    assert january.status == "ok" and january.rank_ic == pytest.approx(1.0)
    assert january.members == 31 and january.valid_signals == 31
    assert january.valid_pairs == 30 and january.missing_labels == 1


def test_future_missing_prices_do_not_change_signal_universe():
    close, membership, scores = _fixture()
    initial = monthly_rank_ic(close, membership, scores).per_date.iloc[1]
    close.loc[initial.label_end, close.columns[1:]] = np.nan
    revised = monthly_rank_ic(close, membership, scores).per_date.iloc[1]
    assert initial.valid_signals == revised.valid_signals == 31
    assert revised.status == "insufficient_pairs" and revised.valid_pairs == 0
    assert revised.missing_labels == 31 and pd.isna(revised.rank_ic)


def test_unknown_membership_and_misalignment_fail_closed():
    close, membership, scores = _fixture()
    bad = membership.astype("boolean")
    bad.iloc[0, 0] = pd.NA
    with pytest.raises(ValueError, match="explicit boolean"):
        monthly_rank_ic(close, bad, scores)
    with pytest.raises(ValueError, match="share calendar"):
        monthly_rank_ic(close, membership, scores.iloc[::-1])


def test_overflowing_forward_return_is_censored_not_ranked():
    close, membership, scores = _fixture()
    january = pd.Timestamp("2022-01-31 16:00", tz=close.index.tz)
    end = close.index[close.index.get_loc(january) + 21]
    close.loc[january, close.columns[0]] = 1e-320
    close.loc[end, close.columns[0]] = 1e308
    result = monthly_rank_ic(close, membership, scores).per_date.set_index("date").loc[january]
    assert result.valid_pairs == 30 and result.missing_labels == 1
    assert result.rank_ic == pytest.approx(1.0)


def test_terminal_session_is_explicitly_unverified_not_silently_omitted():
    close, membership, scores = _fixture()
    result = monthly_rank_ic(close, membership, scores)
    assert result.unverified_tail == close.index[-1]
    assert result.unverified_tail not in set(result.per_date.date)


def test_missing_years_and_periods_remain_visible():
    close, membership, scores = _fixture()
    result = monthly_rank_ic(close, membership, scores)
    periods = result.by_period.set_index("period")
    years = result.by_year.set_index("year")
    assert list(periods.index) == ["train", "validation", "oos"]
    assert list(years.index) == list(range(2005, 2026))
    assert periods.loc["train", "coverage_status"] == "no_signal_dates"
    assert years.loc[2005, "signal_dates"] == 0
    assert pd.isna(years.loc[2005, "mean_rank_ic"])
