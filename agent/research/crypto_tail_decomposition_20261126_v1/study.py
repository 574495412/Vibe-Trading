"""Run native factor diagnostics for a fixed two-head directional tail forecast."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn import __version__ as sklearn_version
from sklearn.linear_model import LogisticRegression, Ridge

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from crypto_peer_spillover_20261126_v1.study import (
    AGENT, DAY, PARENT, PRIMARY, RANKING_2025, Registry, checked, daily_panel, native_review, read,
    receipt, write,
)
from perp_discount_reversal_20261126_v1.study import summarize_tail


DIRECTION = "core_crypto_forecast_direction"
LINEAR = "core_crypto_forecast_mean"
TAIL = "core_crypto_tail_decomposition"
OUTPUTS = ("plain_up", "large_prob", "conditional_up", "mean")
FORECAST_START = pd.Timestamp("2025-07-01", tz="UTC")
COST = .0015
NAMES = (DIRECTION, LINEAR, TAIL)


def freeze(plan):
    files = [
        HERE / "protocol.json", Path(__file__), PARENT, RANKING_2025,
        HERE.parent / "crypto_peer_spillover_20261126_v1/study.py",
        HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
        AGENT / "src/skills/factor-research/SKILL.md", AGENT / "src/factors/registry.py",
        AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/tools/factor_analysis_tool.py",
        *sorted((HERE / "zoo/core").glob("*.py")),
    ]
    value = {"sources": [receipt(path) for path in files], "schedule": plan["historical_schedule"],
             "estimator_version": sklearn_version, "economics_observed_at_freeze": False}
    target = HERE / "freeze.json"
    if target.exists():
        assert read(target) == value
    else:
        write(target, value)


def feature_matrix(plan, panel):
    inputs = read(checked(plan["historical_schedule"]))["daily_sources"]
    close = panel["close"]
    quotes = {}
    for name in close.columns:
        rows = read(checked(inputs[name]))
        stamps = pd.to_datetime([int(row[0]) for row in rows], unit="ms", utc=True) + DAY
        observed = pd.Series([float(row[7]) for row in rows], index=stamps)
        quotes[name] = observed.where(observed.gt(0) & np.isfinite(observed)).reindex(close.index)
    turnover = pd.DataFrame(quotes, index=close.index)
    day_move = np.log(close.div(close.shift(1)))
    prior_turnover = turnover.shift(1).rolling(20).median()
    features = {
        "day_move": day_move,
        "week_move": np.log(close.div(close.shift(7))),
        "volatility": day_move.rolling(14).std(),
        "distance_from_high": close.div(close.rolling(30).max()) - 1,
        "turnover_surprise": np.log(turnover.div(prior_turnover)),
    }
    support = panel["members"].eq(1)
    for frame in features.values():
        support = support & np.isfinite(frame)
    return pd.DataFrame({name: matrix.where(support).rank(axis=1, pct=True).stack(future_stack=True)
                         for name, matrix in features.items()}).dropna()


def train_monthly(matrix, labels):
    """Freeze each fitted model at the UTC first day of its forecast month."""
    clocks = matrix.index.get_level_values(0)
    max_clock = clocks.max()
    resolved = labels.stack(future_stack=True).reindex(matrix.index).to_numpy()
    parameters = {"solver": "lbfgs", "max_iter": 300, "C": 1.0}
    scores, folds = [], []
    months = pd.date_range(FORECAST_START, max_clock, freq="MS")
    for at in months:
        until = at + pd.offsets.MonthBegin()
        matured = (clocks >= at - 180 * DAY) & (clocks + 2 * DAY < at) & np.isfinite(resolved)
        forecast = matrix.loc[(clocks >= at) & (clocks < until)]
        past = matrix.loc[matured]
        observed = resolved[matured]
        assert len(past) >= 1000 and len(forecast) > 0
        large = np.abs(observed) >= .05
        sign = observed > 0
        assert len(np.unique(sign)) == len(np.unique(large)) == len(np.unique(sign[large])) == 2
        logistic = LogisticRegression(**parameters)
        probability = logistic.fit(past, sign).predict_proba(forecast)[:, 1]
        size = logistic.fit(past, large).predict_proba(forecast)[:, 1]
        conditional = logistic.fit(past.loc[large], sign[large]).predict_proba(forecast)[:, 1]
        expectation = Ridge(alpha=1.0).fit(past, observed).predict(forecast)
        scores.append(pd.DataFrame(
            dict(zip(OUTPUTS, (probability, size, conditional, expectation), strict=True)), index=forecast.index,
        ))
        deadline = past.index.get_level_values(0).max() + 2 * DAY
        assert deadline < at
        folds.append({"first_prediction": at.isoformat(), "last_training_exit": deadline.isoformat(),
                      "training_rows": len(past), "large_moves": int(large.sum()), "test_rows": len(forecast)})
    return pd.concat(scores), folds


def tail_snapshot(scores, labels):
    selected = {key: [] for key in (DIRECTION, TAIL)}
    valid = []
    for date in labels.index:
        first = {}
        for name in selected:
            row = scores[name].loc[date]
            ranked = row.loc[row > 0].nlargest(8, keep="first").index
            first[name] = labels.loc[date, ranked].to_numpy()
        if not all(len(values) == 8 and np.isfinite(values).all() for values in first.values()):
            continue
        valid.append(date)
        for name, values in first.items():
            selected[name].extend((1 + values) * (1 - COST) / (1 + COST) - 1)
    return {"matched_dates": len(valid), **{name: summarize_tail(values) for name, values in selected.items()}}


def main():
    plan = read(PARENT)
    freeze(plan)
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    panel, daily_open = daily_panel(plan, output)
    labels = daily_open.shift(-2).div(daily_open.shift(-1)) - 1
    matrix = feature_matrix(plan, panel)
    predictions, folds = train_monthly(matrix, labels)
    cutoff = pd.Timestamp("2026-01-01", tz="UTC")
    early, _ = train_monthly(matrix.loc[matrix.index.get_level_values(0) < cutoff], labels.loc[:cutoff])
    pd.testing.assert_frame_equal(early, predictions.loc[early.index], rtol=1e-13, atol=1e-14)
    write(output / "forecast_clocks.json", {"folds": folds, "prefix_reproduction_rows": len(early)})
    owner = Registry(zoo_root=HERE / "zoo")
    raw = {name: predictions[name].unstack().reindex_like(panel["close"]) for name in OUTPUTS}
    native_panels = {"close": panel["close"], **raw}
    scores = {name: owner.compute(name, native_panels) for name in NAMES}
    assert set(owner.list()) == set(NAMES) and not owner.health()["failed"]
    assert scores[DIRECTION].notna().equals(scores[TAIL].notna())
    assert scores[DIRECTION].notna().equals(scores[LINEAR].notna())
    dates = labels.index
    complete = labels.loc[dates[(dates >= FORECAST_START) & (dates + 2 * DAY <= dates[-1])]]
    dates = complete.index
    slices = {
        "full": dates,
        "2025": dates[dates + 2 * DAY < PRIMARY],
        "2026": dates[dates >= PRIMARY],
    }
    statistics = {name: {} for name in NAMES}
    tails = {}
    for span, subset in slices.items():
        quote = complete.loc[subset].where(scores[TAIL].loc[subset].notna())
        path = output / f"{span}_labels.csv.gz"
        quote.to_csv(path, compression="gzip")
        for name in NAMES:
            statistics[name][span] = native_review(output / name / span, scores[name].loc[subset], path)
        tails[span] = tail_snapshot(scores, complete.loc[subset])
        print("tested native factor slice", span, flush=True)
    full = statistics[TAIL]["full"]
    comparison = tails["full"]
    candidate, control = comparison[TAIL], comparison[DIRECTION]
    passed = bool(
        all(row["status"] == "ok" for row in statistics[TAIL].values())
        and full["ic_mean"] > .03 and full["ir"] > .5 and full["ic_positive_ratio"] > .55
        and all(statistics[TAIL][year]["ic_mean"] > 0 for year in ("2025", "2026"))
        and all(full["ic_mean"] > statistics[name]["full"].get("ic_mean", 1) for name in (DIRECTION, LINEAR))
        and comparison["matched_dates"] >= 40 and candidate["up_5pct"] > control["up_5pct"]
        and candidate["down_5pct"] <= control["down_5pct"] and candidate["median"] >= control["median"]
    )
    result = {"native_factor_analysis_calls": len(slices) * len(NAMES), "registry": owner.health(),
              "diagnostics": statistics, "tail": tails, "advance": passed, "account_runs": 0,
              "orders_enabled": False}
    write(HERE / "result.json", result)
    print({name: result["diagnostics"][name]["full"].get("ic_mean") for name in NAMES}, passed, comparison)


if __name__ == "__main__":
    main()
