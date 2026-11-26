from pathlib import Path
import hashlib

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.gpr_vintages import gpr_risk_states, load_gpr_vintage, select_gpr_vintage


CATALOG = ["2023-03-20", "2023-03-27", "2023-04-03"]
DECISIONS = pd.DataFrame([dict(decision="2023-03-31", decision_at="2023-03-31T16:00:00-04:00")])


def source():
    index = pd.date_range("2022-02-25", "2023-04-03")
    frame = pd.DataFrame({"GPRD": 100., "N10D": 100}, index=index)
    frame.loc["2023-02-25":"2023-03-26", "GPRD"] = 200.
    return frame


def states(frame=None, catalog=CATALOG):
    return gpr_risk_states({"2023-03-27": source() if frame is None else frame}, catalog, DECISIONS)


def test_closed_window_direction_and_conservative_clock():
    row = states().iloc[0]
    assert row.state_known and row.risk_high and row.recent_mean == 200 and row.preceding_mean == 100
    assert row.window_end == "2023-03-26" and row.available_at == "2023-03-28T05:00:00+00:00"
    assert select_gpr_vintage(CATALOG, "2023-03-27T16:00:00-04:00") == "2023-03-20"


def test_future_vintages_and_observations_do_not_change_past():
    original = states()
    frame = source()
    frame.loc[frame.index >= "2023-03-27"] = -999
    pd.testing.assert_frame_equal(original, states(frame), check_exact=True)
    actual = gpr_risk_states({"2023-03-27": source(), "2023-04-03": frame}, CATALOG, DECISIONS)
    pd.testing.assert_frame_equal(original, actual, check_exact=True)


def test_missing_latest_does_not_select_older_successful_file():
    row = gpr_risk_states({"2023-03-20": source()}, CATALOG, DECISIONS).iloc[0]
    assert not row.state_known and row.vintage_date == "2023-03-27"


@pytest.mark.parametrize("kind", ["missing", "nan", "negative", "zero_articles", "fractional_articles", "zero_history"])
def test_bad_selected_source_window_remains_unknown(kind):
    frame = source()
    if kind == "missing": frame = frame.drop(pd.Timestamp("2023-03-01"))
    elif kind == "nan": frame.loc["2023-03-01", "GPRD"] = np.nan
    elif kind == "negative": frame.loc["2023-03-01", "GPRD"] = -1
    elif kind == "zero_articles": frame.loc["2023-03-01", "N10D"] = 0
    elif kind == "fractional_articles": frame["N10D"] = frame.N10D.astype(float); frame.loc["2023-03-01", "N10D"] = 1.5
    else: frame.loc[:"2023-02-24", "GPRD"] = 0
    assert not states(frame).iloc[0].state_known


def test_zero_risk_is_observed_and_equal_means_are_cool():
    frame = source(); frame.GPRD = 100.
    assert not states(frame).iloc[0].risk_high
    frame.loc["2023-03-01", "GPRD"] = 0
    assert states(frame).iloc[0].state_known and not states(frame).iloc[0].risk_high


def test_stale_missing_naive_duplicate_clocks():
    assert not states(catalog=["2023-03-01"]).iloc[0].state_known
    with pytest.raises(ValueError): select_gpr_vintage(CATALOG, "2023-03-31")
    with pytest.raises(ValueError): select_gpr_vintage(CATALOG[::-1], DECISIONS.decision_at.iloc[0])
    with pytest.raises(ValueError): gpr_risk_states({}, CATALOG, pd.concat([DECISIONS, DECISIONS]))
    frame = source(); frame = pd.concat([frame, frame.iloc[[-1]]])
    with pytest.raises(ValueError): states(frame)


def test_dta_identity_hash_and_date_grid(tmp_path: Path):
    path = tmp_path / "data_gpr_daily_recent_20230327.dta"
    dates = pd.date_range("1985-01-01", "2023-03-27")
    frame = pd.DataFrame({"DAY": dates.strftime("%Y%m%d"), "date": dates, "GPRD": np.float32(100), "N10D": 100})
    labels = dict(DAY="DAY", N10D="Number of articles (10 recent newspapers, 1985-)", GPRD="Daily GPR (Index: 1985:2019=100)")
    def write(data, variable_labels=labels):
        data.to_stata(path, write_index=False, version=117, convert_dates={"date": "td"}, variable_labels=variable_labels)
        return hashlib.sha256(path.read_bytes()).hexdigest()
    digest = write(frame)
    result = load_gpr_vintage(path, vintage="2023-03-27", expected_sha256=digest)
    assert len(result) == len(frame) and result.GPRD.eq(100).all()
    with pytest.raises(ValueError): load_gpr_vintage(path, vintage="2023-03-27", expected_sha256="0" * 64)
    with pytest.raises(ValueError): load_gpr_vintage(path, vintage="2023-03-28", expected_sha256=digest)
    digest = write(frame.drop(200))
    with pytest.raises(ValueError): load_gpr_vintage(path, vintage="2023-03-27", expected_sha256=digest)
    digest = write(frame, {**labels, "GPRD": "Monthly or different normalization"})
    with pytest.raises(ValueError): load_gpr_vintage(path, vintage="2023-03-27", expected_sha256=digest)
