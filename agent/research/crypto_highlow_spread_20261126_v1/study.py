"""Screen the daily high-low spread against frozen weekly liquidity controls."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_liquidity_volatility_20261126_v1.study import CONTROLS, GATE, YEARS
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, IndependentShardRead, SIDES, evaluate, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


CANDIDATE = "core_crypto_highlow_spread_28d"
BASELINE = HERE.parent / "crypto_liquidity_volatility_20261126_v1"
PRIOR = BASELINE / "diagnostics/pooled"
CONTROLS_CSV = {name: PRIOR / "gross" / name / "factor.csv.gz" for name in CONTROLS}
LABELS_CSV = {"gross": PRIOR / "gross/labels.csv.gz", "funding": PRIOR / "funding_to_open.csv.gz"}


def score_spread(manifest, dates, pairs):
    reader = IndependentShardRead(manifest)
    calendar = pd.date_range(dates[0] - 28 * DAY, dates[-1], freq="D")
    ranges = {name: {} for name in ("high", "low", "close")}
    for pair in pairs:
        raw = reader(pair, "1d-futures")
        prices = {name: positive_series(raw, name, positive_volume=True) for name in ranges}
        valid = prices["close"].between(prices["low"], prices["high"])
        for name, series in prices.items():
            ranges[name][pair] = series.where(valid).shift(freq=DAY).reindex(calendar)
    panel = {name: pd.DataFrame(values, index=calendar) for name, values in ranges.items()}
    registry = Registry(zoo_root=HERE / "zoo")
    if registry.list() != [CANDIDATE] or registry.health()["failed"]:
        raise ValueError("Spread factor did not load in Registry")
    scores = registry.compute(CANDIDATE, panel)
    middle = dates[len(dates) // 2]
    prefix = registry.compute(CANDIDATE, {name: values.loc[:middle] for name, values in panel.items()})
    pd.testing.assert_frame_equal(scores.loc[:middle], prefix, check_exact=True)
    return scores.loc[dates], dict(reader.calls)


def frame(path):
    result = pd.read_csv(path, index_col=0, float_precision="round_trip")
    result.index = pd.DatetimeIndex(pd.to_datetime(result.index, utc=True)).as_unit("ns")
    assert result.index.is_unique and result.index.is_monotonic_increasing
    assert result.columns.is_unique
    return result


def admission(results):
    pooled = results["pooled"]
    funded = pooled["native"]["with_funding"]
    common = {
        "pooled_ic": funded[CANDIDATE]["ic_mean"] > max(.03, *(funded[n]["ic_mean"] for n in CONTROLS)),
        "annual_ic": all(results[y]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
        "annual_coverage": all(len(results[y]["matched_economic_dates"]) >= 30 for y in YEARS),
    }
    sides = {}
    for side in SIDES:
        checks = {}
        for cost in map(str, COSTS):
            tails = pooled["by_cost_bp"][cost]
            tail = tails[CANDIDATE][side]
            checks[f"tails_{cost}bp"] = tail is not None and all(
                tail["up_5pct"] > tails[n][side]["up_5pct"]
                and tail["down_5pct"] <= tails[n][side]["down_5pct"] for n in CONTROLS
            )
            for year in YEARS:
                values = results[year]["by_cost_bp"][cost]
                candidate = values[CANDIDATE][side]
                checks[f"mean_{year}_{cost}bp"] = candidate is not None and candidate["mean"] > max(
                    0, *(values[n][side]["mean"] for n in CONTROLS)
                )
        sides[side] = {"advance": all(common.values()) and all(checks.values()), "checks": checks}
    return {"shared": common, "sides": sides}


def main():
    anchor = HERE / "freeze.json"
    market = read(GATE)
    manifest = market["manifest"]
    previous = read(BASELINE / "result.json")
    if not market["strategy_inputs_bound_to_native_engine"]:
        raise ValueError("Missing market admission receipt")
    if read(checked(previous["freeze"]))["market_manifest"] != manifest:
        raise ValueError("Archived labels and spread market reference differ")
    freeze = {
        "sources": [receipt(path) for path in (
            Path(__file__), HERE / "protocol.json", HERE / "zoo/core/highlow_spread.py",
            BASELINE / "result.json", BASELINE / "study.py", BASELINE / "freeze.json",
            HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
            HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
            HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
            FT / "research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_inputs.py",
            AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
            AGENT / "src/tools/factor_analysis_tool.py", AGENT / "src/skills/factor-research/SKILL.md",
            *CONTROLS_CSV.values(), *LABELS_CSV.values(),
        )],
        "native_input_gate": receipt(GATE), "manifest": manifest,
        "observed_candidate_outcomes_at_freeze": False, "orders_enabled": False,
    }
    if anchor.exists():
        if read(anchor) != freeze:
            raise ValueError("A frozen input changed")
    else:
        write(anchor, freeze)

    controls = {name: frame(path) for name, path in CONTROLS_CSV.items()}
    labels = {name: frame(path) for name, path in LABELS_CSV.items()}
    first = controls[CONTROLS[0]]
    assert all(x.index.equals(first.index) and x.columns.equals(first.columns)
               for x in (*controls.values(), *labels.values()))
    raw, calls = score_spread(manifest, first.index, first.columns)
    common = raw.notna() & first.notna() & controls[CONTROLS[1]].notna()
    dates = common.index[common.sum(axis=1).ge(40)]
    scores = {name: values.where(common).loc[dates] for name, values in {CANDIDATE: raw, **controls}.items()}
    rank = scores[CANDIDATE].rank(axis=1)
    correlation = {name: rank.corrwith(scores[name].rank(axis=1), axis=1).dropna() for name in CONTROLS}
    periods = {year: dates[dates.year == int(year)] for year in YEARS} | {"pooled": dates}
    root = HERE / "diagnostics"
    root.mkdir()
    results = {
        period: evaluate(root / period, {name: values.loc[keep] for name, values in scores.items()},
                         {name: values.loc[keep] for name, values in labels.items()})
        for period, keep in periods.items()
    }
    evidence = {
        "archived_weeks": len(first.index), "common_weeks": len(dates),
        "common_factor_values": int(common.loc[dates].to_numpy().sum()),
        "median_names_per_week": float(common.loc[dates].sum(axis=1).median()),
        "contracts_checked_in_causal_prefix": len(first.columns), "daily_shard_calls": calls,
        "median_weekly_spearman_to_controls": {k: float(v.median()) for k, v in correlation.items()},
    }
    decision = admission(results)
    write(HERE / "result.json", {
        "freeze": receipt(anchor), "coverage": evidence, "periods": results, "admission": decision,
        "native_factor_analysis_runs": 2 * len(scores) * len(periods),
        "funded_accounts": 0, "orders_enabled": False,
    })
    print(evidence, decision, flush=True)


if __name__ == "__main__":
    main()
