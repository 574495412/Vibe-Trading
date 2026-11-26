"""Test weekday continuation on three years of funding-aware perpetual labels."""

from math import fsum, log
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_extreme_bar_skew_20261126_v1.study import funded_cash
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, GATE, SIDES, IndependentShardRead, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write

START = pd.Timestamp("2024-01-01", tz="UTC")
YEARS = ("2024", "2025", "2026")
WEEKS = 20
LOOKBACK = 7 * WEEKS
FIELDS = ("close", "weekday_mean", "window_mean", "last_day")
CANDIDATE = "core_crypto_same_weekday_seasonality"
CONTROLS = ("core_crypto_weekday_window_momentum", "core_crypto_weekday_daily_reversal")
MODELS = (CANDIDATE, *CONTROLS)


def features(known_close, decision_dates):
    calendar = pd.date_range(decision_dates[0] - LOOKBACK * DAY, decision_dates[-1], freq="D").as_unit("ns")
    close = known_close.reindex(calendar)
    previous_returns = np.log(close).diff()
    # At clock t this series contains the return stamped on candle date t-1.
    same_weekday = pd.concat([previous_returns.shift(7 * k - 1) for k in range(1, WEEKS + 1)], axis=1)
    ready = previous_returns.rolling(LOOKBACK).count().eq(LOOKBACK)
    return pd.DataFrame({
        "close": close,
        "weekday_mean": same_weekday.mean(axis=1, skipna=False),
        "window_mean": previous_returns.shift(1).rolling(LOOKBACK - 1).mean(),
        "last_day": previous_returns,
    }).where(ready).reindex(decision_dates)


def verify_features(known_close, decisions, result):
    split = decisions[len(decisions) // 2]
    prefix = features(known_close.loc[:split], decisions[decisions <= split])
    pd.testing.assert_frame_equal(prefix, result.loc[:split], check_exact=True)
    dates = result.dropna().index
    if dates.empty:
        return 0
    selected = dates[sorted({0, len(dates) // 2, len(dates) - 1})]
    for date in selected:
        def on_candle(lag):
            candle = date - lag * DAY
            return log(known_close.at[candle + DAY]) - log(known_close.at[candle])

        want = (
            known_close.at[date],
            fsum(on_candle(7 * k) for k in range(1, WEEKS + 1)) / WEEKS,
            fsum(on_candle(lag) for lag in range(2, LOOKBACK + 1)) / (LOOKBACK - 1),
            on_candle(1),
        )
        np.testing.assert_allclose(result.loc[date], want, rtol=0, atol=1e-13)
    return len(selected)


def prepare(manifest_record):
    manifest = read(checked(manifest_record))
    schedule = read(checked(manifest["schedule"]))["days"]
    stop = pd.Timestamp(manifest["stop_exclusive"])
    dates = pd.date_range(START, stop - DAY - DELAY, freq="D").as_unit("ns")
    dates = dates[dates.year == (dates + DAY + DELAY).year]
    rows = [schedule[t.date().isoformat()] for t in dates]
    assert all(len(set(row["pairs"])) == 80 and pd.Timestamp(row["latest_input_close"]) < t
               for t, row in zip(dates, rows, strict=True))
    active = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in rows], index=dates).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(manifest_record)
    fields = {name: {} for name in FIELDS}
    gross, funding = {}, {}
    checks = {"formula_values": 0, "causal_prefixes": 0, "funding_sums": 0}
    for pair in active:
        daily = positive_series(reader(pair, "1d-futures"), "close", positive_volume=True)
        assert daily.index.equals(daily.index.normalize())
        known = daily.shift(freq=DAY)
        signals = features(known, dates)
        checks["formula_values"] += verify_features(known, dates, signals)
        checks["causal_prefixes"] += 1
        usable = active[pair] & signals.notna().all(axis=1)
        for name in FIELDS:
            fields[name][pair] = signals[name].where(usable)
        if not usable.any():
            continue
        selected = dates[usable]
        opens = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
        entry = opens.reindex(selected + DELAY).set_axis(selected)
        exit_ = opens.reindex(selected + DAY + DELAY).set_axis(selected)
        marks = positive_series(reader(pair, "1h-mark"), "open")
        cash, count = funded_cash(reader(pair, "1h-funding_rate"), marks, selected)
        checks["funding_sums"] += count
        gross[pair] = exit_.div(entry).sub(1)
        funding[pair] = cash.div(entry)
    panel = {name: pd.DataFrame(values, index=dates) for name, values in fields.items()}
    valid = panel["close"].notna()
    qualified = valid.sum(axis=1).ge(40)
    labels = {name: pd.DataFrame(values, index=dates).reindex(columns=active.columns).loc[qualified]
              for name, values in (("gross", gross), ("funding", funding))}
    checks.update({"candidate_days": len(dates), "days_with_40_contracts": int(qualified.sum()),
                   "factor_values": int(valid.loc[qualified].to_numpy().sum()), "source_reads": dict(reader.calls)})
    return {name: frame.loc[qualified] for name, frame in panel.items()}, labels, checks


def admission(periods):
    pooled = periods["pooled"]["native"]["with_funding"]
    common = {
        "pooled_rank_ic": pooled[CANDIDATE]["ic_mean"] > max(.03, *(pooled[name]["ic_mean"] for name in CONTROLS)),
        "annual_rank_ic": all(periods[y]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
        "annual_coverage": all(len(periods[y]["matched_economic_dates"]) >= 250 for y in YEARS),
    }
    sides = {}
    for side in SIDES:
        flags = dict(common)
        for cost in map(str, COSTS):
            rows = periods["pooled"]["by_cost_bp"][cost]
            probe = rows[CANDIDATE][side]
            flags[f"tail_{cost}bp"] = probe is not None and all(
                probe["up_5pct"] > rows[name][side]["up_5pct"] and probe["down_5pct"] <= rows[name][side]["down_5pct"]
                for name in CONTROLS
            )
            for year in YEARS:
                annual = periods[year]["by_cost_bp"][cost]
                target = annual[CANDIDATE][side]
                flags[f"mean_{year}_{cost}bp"] = target is not None and target["mean"] > max(
                    0, *(annual[name][side]["mean"] for name in CONTROLS),
                )
        sides[side] = {"advance": all(flags.values()), "checks": flags}
    return sides


def freeze(gate, manifest):
    files = [HERE / "protocol.json", Path(__file__), AGENT.parent / "pyproject.toml",
             *(HERE.parent / name / "study.py" for name in ("crypto_extreme_bar_skew_20261126_v1",
                 "crypto_weekly_high_anchor_20261126_v1", "crypto_signed_semivariance_20261126_v1",
                 "perp_discount_reversal_20261126_v1")),
             FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/skills/factor-research/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    source_head = check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip()
    payload = {"files": [receipt(file) for file in files], "market_gate": gate, "manifest": manifest,
               "source_head": source_head, "economics_observed_at_freeze": False}
    path = HERE / "freeze.json"
    if path.exists():
        assert read(path) == payload
    else:
        write(path, payload)
    return receipt(path)


def main():
    gate = receipt(GATE)
    verified = read(checked(gate))
    assert verified["checked_full_native_runner_and_sources"]
    manifest = verified["manifest"]
    frozen = freeze(gate, manifest)
    panel, target, checks = prepare(manifest)
    print(checks, flush=True)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel) for name in MODELS}
    assert all(score.notna().equals(panel["close"].notna()) for score in scores.values())
    root = HERE / "diagnostics"
    root.mkdir()
    dates = panel["close"].index
    periods = {}
    for name in (*YEARS, "near_two_years", "pooled"):
        if name == "pooled":
            use = dates
        elif name == "near_two_years":
            use = dates[dates.year >= 2025]
        else:
            use = dates[dates.year == int(name)]
        periods[name] = evaluate(root / name, {key: frame.loc[use] for key, frame in scores.items()},
                                 {key: frame.loc[use] for key, frame in target.items()})
        print(name, len(periods[name]["matched_economic_dates"]), flush=True)
    verdict = admission(periods)
    write(HERE / "result.json", {"freeze": frozen, "coverage": checks, "periods": periods,
                                 "native_factor_analysis_calls": 2 * len(scores) * len(periods),
                                 "admission": verdict, "funded_accounts": 0, "orders_enabled": False})
    print(verdict, flush=True)


if __name__ == "__main__":
    main()
