"""Scalar price labels and raw Cboe/zoneinfo macro admission reconciliation."""

import csv
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from common import HERE, read, save
from prepare_features import panel


def main():
    p = read(HERE / "protocol.json")
    out = HERE / "runtime/features"
    price = panel(p["unit_price_path"])
    blocked = panel(p["nonordinary_path"])
    labels = panel(out / "labels.csv")
    base = panel(out / "baseline.csv")
    ends = pd.to_datetime(panel(out / "label_ends.csv").iloc[:, 0])
    clocks = pd.read_csv(out / "macro_clock.csv", index_col=0, parse_dates=True)
    state = panel(out / "macro_vix_lagged.csv")
    with Path(p["vix_source"]).open(newline="") as file:
        raw = {datetime.strptime(r["DATE"], "%m/%d/%Y").date(): r for r in csv.DictReader(file)}
    label_checks = macro_checks = interaction_checks = 0
    grid = list(price.index)
    positions = {day: i for i, day in enumerate(grid)}
    ny = ZoneInfo("America/New_York")
    for day in labels.index:
        end = ends.at[day]
        lo, hi = positions[day], positions[end]
        prior = grid[lo - 1]
        assert pd.Timestamp(clocks.at[day, "source_session"]) == prior
        available = datetime.combine(prior.date(), time(17, 15), ny).astimezone(timezone.utc)
        opened = datetime.combine(day.date(), time(9, 30), ny).astimezone(timezone.utc)
        assert pd.Timestamp(clocks.at[day, "available_at"]) == available and available < opened
        vix = float(raw[prior.date()]["CLOSE"]) / 100.0
        for symbol in labels:
            values = price[symbol].iloc[lo : hi + 1].to_numpy()
            valid = (
                pd.notna(base.at[day, symbol])
                and np.isfinite(values).all()
                and (values > 0).all()
                and not blocked[symbol].iloc[lo + 1 : hi + 1].any()
            )
            if valid:
                assert abs(labels.at[day, symbol] - (values[-1] / values[0] - 1.0)) < 1e-12
            else:
                assert pd.isna(labels.at[day, symbol])
            if pd.notna(base.at[day, symbol]):
                assert abs(state.at[day, symbol] - vix) < 1e-12
            else:
                assert pd.isna(state.at[day, symbol])
            label_checks += 1
            macro_checks += 1
    for name in p["stock_factor_ids"]:
        original = panel(Path(p["cached_feature_dir"]) / (name + ".csv"))
        value = panel(out / (name + ".csv"))
        pd.testing.assert_frame_equal(original, value, check_exact=True)
        product = panel(out / ("state_x_" + name + ".csv"))
        for day in value.index:
            x = value.loc[day].to_numpy()
            eligible = np.isfinite(x) & base.loc[day].notna().to_numpy()
            rank = np.full(len(x), np.nan)
            rank[eligible] = (rankdata(x[eligible], method="average") / eligible.sum() - 0.5) * 3.46
            expected = rank * state.loc[day].to_numpy()
            observed = product.loc[day].to_numpy()
            assert np.array_equal(np.isnan(observed), np.isnan(expected))
            assert np.allclose(observed, expected, equal_nan=True, rtol=1e-12, atol=1e-12)
            interaction_checks += len(x)
    save(
        HERE / "input_verification.json",
        dict(
            scalar_price_label_cells=label_checks,
            macro_state_cells=macro_checks,
            macro_source_clock_checks=len(clocks),
            scipy_rank_interaction_cells=interaction_checks,
            cached_stock_characteristics_exact=True,
            no_current_session_vix_used=True,
            source_first_seen_certified=False,
            no_new_account_or_return_claim=True,
            passed=True,
        ),
    )
    print("FOREST_INPUT_CHECKS_PASSED", label_checks, macro_checks, interaction_checks, flush=True)


if __name__ == "__main__":
    main()
