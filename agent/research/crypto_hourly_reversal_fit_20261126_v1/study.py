"""Fit 2024 coin-level hourly responses and screen on untouched later clocks."""

from math import fsum
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DELAY, GATE, IndependentShardRead, SIDES, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, Registry, checked, read, receipt, write


HOUR = pd.Timedelta(hours=1)
HOLD = 4 * HOUR
MAX_FUNDING_GAP = 9 * HOUR
TRAIN_END = pd.Timestamp("2025-01-01T00:00:00Z")
MINIMUM_TRAINING = 360
YEARS = ("2025", "2026")
CANDIDATE = "core_fixed_hourly_reversal_fit"
CONTROL = "core_rolling_reference_recent_1h"
REFERENCE_ZOO = HERE.parent / "crypto_rolling_reference_20261126_v1" / "zoo"


def settlement_cash(events, quote, clocks):
    values = events.set_index("date").funding_rate
    times = values.index.as_unit("ns")
    if not times.is_unique or not times.is_monotonic_increasing or not times.equals(times.floor("h")):
        raise ValueError("Funding timestamp tape is not a unique increasing hourly series")
    tick_rates = (values * quote.reindex(values.index)).to_numpy()
    start = (clocks + DELAY).as_unit("ns").asi8
    end = (clocks + DELAY + HOLD).as_unit("ns").asi8
    left = times.asi8.searchsorted(start, side="right")
    right = times.asi8.searchsorted(end, side="right")
    bracketed = np.flatnonzero((left > 0) & (right < len(times)))
    cash = np.full(len(clocks), np.nan)
    gaps = np.r_[False, np.diff(times.asi8) > MAX_FUNDING_GAP.value].cumsum()
    for offset in bracketed:
        a, b = left[offset], right[offset]
        if gaps[b] == gaps[a - 1] and np.isfinite(tick_rates[a:b]).all():
            cash[offset] = fsum(tick_rates[a:b])
    return pd.Series(cash, index=clocks)


def regress(lagged, forward):
    finite = np.isfinite(lagged) & np.isfinite(forward)
    x, y = lagged.loc[finite].to_numpy(), forward.loc[finite].to_numpy()
    if len(x) < MINIMUM_TRAINING:
        return None
    xc = x - x.mean()
    variance = np.dot(xc, xc)
    if variance <= 0 or not np.isfinite(variance):
        return None
    slope = float(np.dot(xc, y - y.mean()) / variance)
    return {
        "slope": slope,
        "intercept": float(y.mean() - slope * x.mean()),
        "observations": len(x),
        "last_label_close_utc": (lagged.loc[finite].index[-1] + HOLD + DELAY).isoformat(),
    }


def observed_features(closes, clocks):
    earlier = closes.reindex(clocks - HOUR).set_axis(clocks)
    current = closes.reindex(clocks)
    return current, np.log(current.div(earlier))


def historical_panel(reference):
    manifest = read(checked(reference))
    schedule = read(checked(manifest["schedule"]))["days"]
    first = pd.Timestamp(manifest["first_time"])
    last = pd.Timestamp(manifest["stop_exclusive"])
    if first != pd.Timestamp("2024-01-01T00:00:00Z"):
        raise ValueError("Wrong fixed calibration anchor")
    training = pd.date_range(first, TRAIN_END - HOLD - DELAY, freq=HOLD).as_unit("ns")
    dates = pd.date_range(TRAIN_END, last - HOLD - DELAY, freq=HOLD).as_unit("ns")
    daily = dates.normalize().unique()
    members = []
    for date in daily:
        row = schedule[date.strftime("%Y-%m-%d")]
        if len(set(row["pairs"])) != 80 or pd.Timestamp(row["latest_input_close"]) >= date:
            raise ValueError(f"Invalid time or pool at {date}")
        members.append(dict.fromkeys(row["pairs"], True))
    active = pd.DataFrame(members, index=daily).sort_index(axis=1).eq(True)
    active = active.reindex(dates.normalize()).set_axis(dates)
    reader = IndependentShardRead(reference)
    panel = {key: {} for key in ("close", "recent_hour_log_return", "calibration_slope")}
    labels = {"gross": {}, "funding": {}}
    model = {}
    midpoint = dates[len(dates) // 2]
    prefixes = zero_funding = funding_checks = 0
    for pair in active:
        quotes = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
        hour = positive_series(reader(pair, "1h-futures"), "close", positive_volume=True).shift(
            freq=HOUR
        )
        _, x = observed_features(hour, training)
        x_open = quotes.reindex(training + DELAY).set_axis(training)
        x_exit = quotes.reindex(training + HOLD + DELAY).set_axis(training)
        trained = regress(x, np.log(x_exit.div(x_open)))
        if trained is None:
            continue
        model[pair] = trained
        current, past = observed_features(hour, dates)
        _, prefix = observed_features(hour.loc[:midpoint], dates[dates <= midpoint])
        pd.testing.assert_series_equal(past.loc[:midpoint], prefix, check_exact=True)
        prefixes += 1
        matched = dates[active[pair] & past.notna()]
        panel["close"][pair] = current.loc[matched]
        panel["recent_hour_log_return"][pair] = past.loc[matched]
        panel["calibration_slope"][pair] = pd.Series(trained["slope"], index=matched)
        if not len(matched):
            continue
        end = quotes.reindex(matched + HOLD + DELAY).set_axis(matched)
        entry = quotes.reindex(matched + DELAY).set_axis(matched)
        gross = end.div(entry).sub(1)
        mark = positive_series(reader(pair, "1h-mark"), "open")
        funding = settlement_cash(reader(pair, "1h-funding_rate"), mark, matched)
        funding_checks += int(funding.notna().sum())
        zero_funding += int(funding.eq(0).sum())
        labels["gross"][pair] = gross
        labels["funding"][pair] = funding.div(entry)
    frames = {key: pd.DataFrame(values, index=dates) for key, values in panel.items()}
    eligible = frames["close"].count(axis=1).ge(40)
    targets = {key: pd.DataFrame(values, index=dates).reindex(columns=frames["close"].columns)
               .loc[eligible] for key, values in labels.items()}
    return {key: frame.loc[eligible] for key, frame in frames.items()}, targets, model, {
        "covered_contracts": len(model),
        "unfitted_contracts": sorted(set(active.columns) - model.keys()),
        "candidate_negative_slopes": sum(record["slope"] < 0 for record in model.values()),
        "calendar_rows": len(dates), "eligible_rows": int(eligible.sum()),
        "causal_prefix_checks": prefixes, "funding_label_checks": funding_checks,
        "bracketed_labels_with_zero_funding": zero_funding,
    }


def admission(results):
    overall = results["pooled"]
    factors = overall["native"]["with_funding"]
    shared = {
        "pooled_ic": factors[CANDIDATE]["ic_mean"] > max(.03, factors[CONTROL]["ic_mean"]),
        "positive_ic_in_both_years": all(
            results[year]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for year in YEARS
        ),
        "sample_support": all(len(results[year]["matched_economic_dates"]) >= 500 for year in YEARS),
    }
    by_side = {}
    for side in SIDES:
        checks = {}
        for fee in map(str, COSTS):
            outcomes = overall["by_cost_bp"][fee]
            picked, control = (outcomes[name][side] for name in (CANDIDATE, CONTROL))
            checks[f"tail_{fee}bp"] = (
                picked["up_5pct"] > control["up_5pct"] and picked["down_5pct"] <= control["down_5pct"]
            )
            for year in YEARS:
                yearly = results[year]["by_cost_bp"][fee]
                checks[f"{year}_mean_{fee}bp"] = yearly[CANDIDATE][side]["mean"] > (
                    max(0, yearly[CONTROL][side]["mean"])
                )
        by_side[side] = {"checks": checks, "advance": all(shared.values()) and all(checks.values())}
    return {"shared": shared, "by_side": by_side}


def main():
    gate = receipt(GATE)
    observed = read(checked(gate))
    if not observed["checked_full_native_runner_and_sources"]:
        raise ValueError("Unverified native price inputs")
    model_sources = [
        Path(__file__), HERE / "protocol.json", HERE / "zoo/core/fitted_reversal.py",
        REFERENCE_ZOO / "core/rolling_reference_recent.py",
        HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
        HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
        HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
        *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                    "src/skills/factor-research/SKILL.md",
                                    "src/tools/factor_analysis_tool.py")),
    ]
    registration = {
        "sources": [receipt(path) for path in model_sources],
        "native_input_gate": gate, "market_manifest": observed["manifest"],
        "evaluation_economics_observed_at_freeze": False, "orders_enabled": False,
    }
    freeze = HERE / "freeze.json"
    if freeze.exists():
        if read(freeze) != registration:
            raise ValueError("Frozen inputs changed")
    else:
        write(freeze, registration)
    registry = Registry(zoo_root=HERE / "zoo")
    baseline = Registry(zoo_root=REFERENCE_ZOO)
    if CANDIDATE not in registry.list() or CONTROL not in baseline.list():
        raise ValueError(f"Frozen factors did not register: {registry.health()} {baseline.health()}")
    panel, labels, model, coverage = historical_panel(observed["manifest"])
    model_path = HERE / "calibration.json"
    fitted = {"fit_ends_before": TRAIN_END.isoformat(), "models": model}
    if model_path.exists():
        if read(model_path) != fitted:
            raise ValueError("The calibration changed during the replay retry")
    else:
        write(model_path, fitted)
    scores = {CANDIDATE: registry.compute(CANDIDATE, panel),
              CONTROL: baseline.compute(CONTROL, panel)}
    if not scores[CANDIDATE].notna().equals(scores[CONTROL].notna()):
        raise ValueError("Candidate and control use different available scores")
    root = HERE / "diagnostics"
    root.mkdir()
    dates = panel["close"].index
    periods = {name: dates[dates.year == int(name)] for name in YEARS} | {"pooled": dates}
    results = {}
    for name, keep in periods.items():
        results[name] = evaluate(root / name, {role: x.loc[keep] for role, x in scores.items()},
                                 {role: x.loc[keep] for role, x in labels.items()})
        print(name, len(results[name]["matched_economic_dates"]), flush=True)
    verdict = admission(results)
    write(HERE / "result.json", {
        "freeze": receipt(freeze), "calibration": receipt(model_path), "coverage": coverage,
        "periods": results, "admission": verdict, "funded_accounts": 0, "orders_enabled": False,
        "native_factor_analysis_runs": 2 * len(scores) * len(periods),
    })
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
