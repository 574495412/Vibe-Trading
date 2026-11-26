"""Walk-forward test of the equal forecast combination in Fieberg et al."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_highlow_spread_20261126_v1.study import frame
from crypto_momentum_liquidity_20261126_v1.study import daily_archives, quote_history
from crypto_weekly_high_anchor_20261126_v1.study import COSTS, DAY, DELAY, GATE, SIDES, WEEK, evaluate
from perp_discount_reversal_20261126_v1.study import AGENT, Registry, checked, read, receipt, write
from src.quantlib.combination import combine_factors


PRIOR = HERE.parent / "crypto_weekly_high_anchor_20261126_v1"
ARTIFACTS = PRIOR / "diagnostics/pooled"
ELIGIBILITY = ARTIFACTS / "gross/core_weekly_high_anchor/factor.csv.gz"
LABELS = {"gross": ARTIFACTS / "gross/labels.csv.gz", "funding": ARTIFACTS / "funding_to_open.csv.gz"}
HORIZONS = (3, 5, 10, 20, 50, 100, 200)
WINDOW = 26
CANDIDATE = "core_crypto_price_volume_trend_forecast"
CONTROLS = ("price_only_forecast", "weekly_reversal")
YEARS = (2025, 2026)


def prepare(seal, eligible):
    _, sources = daily_archives(read(checked(seal)))
    clock = eligible.index
    days = pd.date_range(clock[0] - max(HORIZONS) * DAY, clock[-1], freq="D")
    daily = {field: pd.DataFrame(index=days, columns=eligible.columns, dtype=float)
             for field in ("close", "quote")}
    for pair in eligible.columns:
        quotes = quote_history(pair, sources).reindex(days)
        for field in daily:
            daily[field][pair] = quotes[field]
    inputs = {
        f"{name}_{period}": values.rolling(period).mean().div(values).loc[clock]
        for name, values in daily.items() for period in HORIZONS
    }
    reversal = -daily["close"].pct_change(7, fill_method=None).loc[clock]
    common = eligible & reversal.notna()
    for values in inputs.values():
        common &= values.notna()
    count = common.sum(axis=1)
    common = common & count.ge(40).to_numpy()[:, None]
    ranks = {name: values.where(common).rank(axis=1).sub(1).div(count - 1, axis=0).sub(.5)
             for name, values in inputs.items()}
    return daily["close"].loc[clock].where(common), ranks, reversal.where(common)


def forecasts(ranks, forward):
    fitted, checked_rows = {}, 0
    for name, ranks_by_date in ranks.items():
        usable = forward.notna() & ranks_by_date.notna()
        x, y = ranks_by_date.where(usable), forward.where(usable)
        xc, yc = x.sub(x.mean(axis=1), axis=0), y.sub(y.mean(axis=1), axis=0)
        variance = xc.pow(2).sum(axis=1)
        slopes = xc.mul(yc).sum(axis=1).div(variance.where(variance.gt(0) & usable.sum(axis=1).ge(40)))
        for date in slopes.dropna().index[::25]:
            xs, ys = x.loc[date].dropna(), y.loc[date].dropna()
            _, independent = np.linalg.lstsq(np.column_stack((np.ones(len(xs)), xs)), ys, rcond=None)[0]
            np.testing.assert_allclose(slopes.at[date], independent, atol=1e-12, rtol=0)
            checked_rows += 1
        maturity = slopes.index + WEEK + DELAY
        mature_count = maturity.searchsorted(slopes.index, side="left")
        trailing = slopes.rolling(WINDOW).mean().to_numpy()
        mean = pd.Series(np.nan, index=slopes.index)
        valid = mature_count >= WINDOW
        mean.iloc[np.flatnonzero(valid)] = trailing[mature_count[valid] - 1]
        fitted[name] = ranks_by_date.mul(mean, axis=0)
    combined = combine_factors(fitted, standardize=False)
    price_only = combine_factors({n: x for n, x in fitted.items() if n.startswith("close_")}, standardize=False)
    expected = sum(fitted.values()).div(len(fitted))
    complete = expected.notna()
    np.testing.assert_allclose(combined.composite.where(complete), expected, rtol=0, atol=1e-12)
    return combined.composite.where(complete), price_only.composite.where(complete), checked_rows


def admission(results):
    pooled = results["pooled"]
    ic = pooled["native"]["with_funding"]
    shared = {
        "pooled_ic": ic[CANDIDATE]["ic_mean"] > max(.03, *(ic[n]["ic_mean"] for n in CONTROLS)),
        "positive_annual_ic": all(results[str(y)]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for y in YEARS),
        "enough_annual_weeks": all(len(results[str(y)]["matched_economic_dates"]) >= 30 for y in YEARS),
    }
    legs = {}
    for leg in SIDES:
        flags = {}
        for fee in map(str, COSTS):
            tails = pooled["by_cost_bp"][fee]
            value = tails[CANDIDATE][leg]
            flags[f"tails_{fee}bp"] = value is not None and all(
                value["up_5pct"] > tails[n][leg]["up_5pct"] and value["down_5pct"] <= tails[n][leg]["down_5pct"]
                for n in CONTROLS
            )
            for year in YEARS:
                annual = results[str(year)]["by_cost_bp"][fee]
                flags[f"mean_{year}_{fee}bp"] = annual[CANDIDATE][leg] is not None and all(
                    annual[CANDIDATE][leg]["mean"] > max(0, annual[n][leg]["mean"]) for n in CONTROLS
                )
        legs[leg] = {"advance": all(shared.values()) and all(flags.values()), "checks": flags}
    return {"shared": shared, "legs": legs}


def main():
    anchor = HERE / "freeze.json"
    gate = receipt(GATE)
    market = read(checked(gate))["manifest"]
    previous = read(checked(read(PRIOR / "result.json")["frozen"]))
    assert previous["market_manifest"] == market
    schedule_refs, _ = daily_archives(read(checked(market)))
    freeze = {
        "sources": [receipt(path) for path in (
            Path(__file__), HERE / "protocol.json", HERE / "zoo/core/trend_forecast.py", PRIOR / "result.json",
            ELIGIBILITY, *LABELS.values(), PRIOR / "study.py",
            HERE.parent / "crypto_momentum_liquidity_20261126_v1/study.py",
            HERE.parent / "crypto_highlow_spread_20261126_v1/study.py",
            AGENT / "src/quantlib/combination.py", AGENT / "src/factors/registry.py",
            AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/tools/factor_analysis_tool.py",
        )],
        "market": market, "gate": gate, "turnover_schedules": schedule_refs,
        "candidate_outcomes_observed_at_freeze": False, "orders_enabled": False,
    }
    if anchor.exists():
        assert read(anchor) == freeze
    else:
        write(anchor, freeze)
    eligible = frame(ELIGIBILITY).notna()
    labels = {name: frame(path) for name, path in LABELS.items()}
    assert all(x.index.equals(eligible.index) and x.columns.equals(eligible.columns) for x in labels.values())
    close, ranks, reversal = prepare(market, eligible)
    target = labels["gross"] - labels["funding"]
    candidate, price, checks = forecasts(ranks, target)
    cut = candidate.index[len(candidate) // 2]
    prefix, _, _ = forecasts({n: x.loc[:cut] for n, x in ranks.items()}, target.loc[:cut])
    pd.testing.assert_frame_equal(candidate.loc[:cut], prefix, check_exact=True)
    registry = Registry(zoo_root=HERE / "zoo")
    score = registry.compute(CANDIDATE, {"close": close, "forecast": candidate})
    dates = score.index[(score.index.year >= YEARS[0]) & score.count(axis=1).ge(40)]
    scores = {CANDIDATE: score, CONTROLS[0]: price, CONTROLS[1]: reversal.where(score.notna())}
    windows = {str(y): dates[dates.year == y] for y in YEARS} | {"pooled": dates}
    root = HERE / "diagnostics"
    root.mkdir()
    results = {
        window: evaluate(root / window, {n: x.loc[keep] for n, x in scores.items()},
                         {n: x.loc[keep] for n, x in labels.items()})
        for window, keep in windows.items()
    }
    decision = admission(results)
    write(HERE / "result.json", {"freeze": receipt(anchor), "periods": results, "admission": decision,
                                 "checked_slopes": checks, "native_runs": len(windows) * len(scores) * 2,
                                 "orders_enabled": False})
    print(decision, flush=True)


if __name__ == "__main__":
    main()
