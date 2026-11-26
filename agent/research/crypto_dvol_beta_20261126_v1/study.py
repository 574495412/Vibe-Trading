"""Evaluate option-implied volatility exposure on the Freqtrade price cohorts."""

from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, PLANS as RECENT, Registry, checked, loaded_bars,
    native_review, read, receipt, write,
)
from perp_discount_reversal_20261126_v1.study import summarize_tail


EARLY = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1/annual_2024/registrations/original-plan.json"
PLANS = {"2024": EARLY, **RECENT}
DAY = pd.Timedelta(days=1)
WEEK = 7 * DAY
LOOKBACK = 60
MODELS = tuple(f"core_dvol_{label}" for label in ("middle", "low", "btc_middle"))


def verified_dvol():
    verified = read(HERE / "source_verification.json")
    rows = []
    for record in verified["raw_inputs"]:
        path = checked(record)
        if not path.name.startswith("daily_"):
            continue
        doc = read(path)
        assert not doc["result"]["continuation"]
        rows.extend(doc["result"]["data"])
    frame = pd.DataFrame(rows, columns=["open_clock", "open", "high", "low", "close"])
    stamps = pd.DatetimeIndex(pd.to_datetime(frame["open_clock"], unit="ms", utc=True))
    assert len(stamps) == verified["rows"]
    assert stamps.equals(pd.date_range(stamps[0], stamps[-1], freq="D"))
    assert np.isfinite(frame["close"]).all() and frame["close"].gt(0).all()
    return frame["close"].set_axis(stamps + DAY)


def daily_prices(plan, sources, pair, calendar):
    values = loaded_bars(plan, sources, pair, "1d", "close")
    assert values.index.equals(values.index.normalize())
    return values.set_axis(values.index + DAY).reindex(calendar)


def regression(y, btc, dv):
    variance_x = btc.rolling(LOOKBACK).var()
    variance_z = dv.rolling(LOOKBACK).var()
    cov_xz = btc.rolling(LOOKBACK).cov(dv)
    cov_yx = y.rolling(LOOKBACK).cov(btc)
    cov_yz = y.rolling(LOOKBACK).cov(dv)
    product = variance_x * variance_z
    determinant = product - cov_xz.pow(2)
    safe = determinant.where(determinant > 1e-12 * product)
    partial = (cov_yz * variance_x - cov_yx * cov_xz).div(safe)
    marginal = cov_yx.div(variance_x.where(variance_x > 0))
    return partial, marginal


def independently_check(y, btc, dv, estimates, eligible):
    partial, marginal = estimates
    clocks = partial.loc[eligible].dropna().index
    if not len(clocks):
        return 0
    picks = clocks[sorted({0, len(clocks) // 2, len(clocks) - 1})]
    for clock in picks:
        dates = pd.date_range(clock - (LOOKBACK - 1) * DAY, clock, freq="D")
        target, x, z = (series.loc[dates].to_numpy() for series in (y, btc, dv))
        design = np.column_stack((np.ones(LOOKBACK), x, z))
        oracle = np.linalg.lstsq(design, target, rcond=None)[0][2]
        btc_oracle = np.linalg.lstsq(design[:, :2], target, rcond=None)[0][1]
        np.testing.assert_allclose([partial.at[clock], marginal.at[clock]], [oracle, btc_oracle],
                                   atol=1e-10, rtol=0)
    return len(picks)


def measure(plan, volatility):
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    assert start == start.normalize()
    weekly = pd.date_range(start, stop - WEEK - DELAY, freq=WEEK)
    calendar = pd.date_range(start - (LOOKBACK + 2) * DAY, weekly[-1], freq=DAY)
    schedule = read(checked(plan["historical_schedule"]))["days"]
    sources = read(checked(plan["data_receipts"]))
    ranked = [schedule[clock.date().isoformat()] for clock in weekly]
    for clock, row in zip(weekly, ranked, strict=True):
        assert pd.Timestamp(row["latest_input_close"]) < clock and len(set(row["pairs"])) == 80
    universe = sorted(set().union(*(set(row["pairs"]) for row in ranked)) - {BTC})
    membership = pd.DataFrame([dict.fromkeys(row["pairs"], True) for row in ranked],
                              index=weekly).reindex(columns=universe).eq(True)
    btc = np.log(daily_prices(plan, sources, BTC, calendar)).diff()
    dv = volatility.reindex(calendar).diff()
    assert dv.loc[start - (LOOKBACK - 1) * DAY:].notna().all()
    iv, market, close = {}, {}, {}
    ols_checks = 0
    prefix_boundary = weekly[len(weekly) // 2]
    for pair in universe:
        price = daily_prices(plan, sources, pair, calendar)
        target = np.log(price).diff()
        full = regression(target, btc, dv)
        prior = regression(target.loc[:prefix_boundary], btc.loc[:prefix_boundary], dv.loc[:prefix_boundary])
        for expected, actual in zip(full, prior, strict=True):
            pd.testing.assert_series_equal(expected.loc[:prefix_boundary], actual, check_exact=True)
        ols_checks += independently_check(target, btc, dv, full, weekly[membership[pair]])
        local, market_beta = (value.reindex(weekly) for value in full)
        supported = membership[pair] & local.notna() & market_beta.notna()
        iv[pair] = local.where(supported)
        market[pair] = market_beta.where(supported)
        close[pair] = price.reindex(weekly).where(supported)
    on_close = pd.DataFrame(close, index=weekly)
    dates = weekly[on_close.count(axis=1).ge(40)]
    inputs = {"close": on_close.loc[dates], "dvol_beta": pd.DataFrame(iv, index=weekly).loc[dates],
              "btc_beta": pd.DataFrame(market, index=weekly).loc[dates]}
    quotes = {}
    for pair in universe:
        if inputs["close"][pair].notna().any():
            bars = loaded_bars(plan, sources, pair, "5m", "open")
            opening = bars.reindex(dates + DELAY).set_axis(dates)
            closing = bars.reindex(dates + DELAY + WEEK).set_axis(dates)
            quotes[pair] = closing.div(opening).sub(1)
    labels = pd.DataFrame(quotes, index=dates).reindex(columns=universe).where(inputs["close"].notna())
    coverage = {"possible": len(weekly), "qualified": len(dates), "historical_assets": len(universe),
                "partial_and_marginal_ols_checks": ols_checks, "prefix_checks": len(universe) * 2,
                "active_min": int(inputs["close"].count(axis=1).min())}
    return inputs, labels, coverage


def payoff(scores, targets):
    values = {name: [] for name in MODELS}
    common = []
    for clock, rows in targets.iterrows():
        chosen = {name: rows.reindex(frame.loc[clock].nlargest(8).index).to_numpy()
                  for name, frame in scores.items()}
        if not all(len(row) == 8 and np.isfinite(row).all() for row in chosen.values()):
            continue
        common.append(clock.isoformat())
        for name, points in chosen.items():
            values[name].extend(points)
    results = {}
    for bp in (15, 8):
        fee = bp / 10000
        results[str(bp)] = {}
        for name, raw in values.items():
            net = (1 + np.asarray(raw)) * (1 - fee) / (1 + fee) - 1
            stats = summarize_tail(net.tolist())
            if stats is not None:
                stats["mean"] = float(net.mean())
            results[str(bp)][name] = stats
    return {"comparison_clocks": common, "by_cost": results}


def evaluate(results):
    candidate, *controls = MODELS
    pooled = results["full"]["native"]
    checks = {
        "all_native_ok": all(x["status"] == "ok" for row in results.values() for x in row["native"].values()),
        "pooled_ic": pooled[candidate]["ic_mean"] > max(.02, *(pooled[n]["ic_mean"] for n in controls)),
        "pooled_ir": pooled[candidate]["ir"] > .15,
    }
    for year in PLANS:
        item = results[year]
        checks[f"{year}_ic"] = item["native"][candidate]["ic_mean"] > 0
        checks[f"{year}_sample"] = len(item["payoff"]["comparison_clocks"]) >= 35
        for bp, cohort in item["payoff"]["by_cost"].items():
            a = cohort[candidate]
            checks[f"{year}_{bp}bp"] = a is not None and (
                a["mean"] > max(0, *(cohort[n]["mean"] for n in controls))
                and a["up_5pct"] > max(cohort[n]["up_5pct"] for n in controls)
                and a["down_5pct"] <= max(cohort[n]["down_5pct"] for n in controls)
            )
    return checks


def main():
    zoo = HERE / "zoo"
    related = [HERE / "protocol.json", Path(__file__), HERE / "source_verification.json",
               AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
               AGENT / "src/tools/factor_analysis_tool.py",
               HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
               *sorted(zoo.glob("core/*.py"))]
    manifest = {"files": [receipt(path) for path in related], "plans": {y: receipt(p) for y, p in PLANS.items()},
                "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                "economic_results_observed": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == manifest
    else:
        write(anchor, manifest)
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"], registry.health()
    raw = verified_dvol()
    prepared, coverage = {}, {}
    for year, path in manifest["plans"].items():
        fields, prices, coverage[year] = measure(read(checked(path)), raw)
        scores = {name: registry.compute(name, fields) for name in MODELS}
        assert all(values.notna().equals(fields["close"].notna()) for values in scores.values())
        prepared[year] = scores, prices
        print(year, coverage[year], flush=True)
    prepared["full"] = (
        {name: pd.concat([scores[name] for scores, _ in prepared.values()]).sort_index(axis=1)
         for name in MODELS},
        pd.concat([prices for _, prices in prepared.values()]).sort_index(axis=1),
    )
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    results = {}
    for label, (scores, target) in prepared.items():
        folder = output / label
        folder.mkdir()
        labels = folder / "labels.csv.gz"
        target.to_csv(labels, compression="gzip")
        results[label] = {"native": {name: native_review(folder / name, x, labels) for name, x in scores.items()},
                          "payoff": payoff(scores, target)}
    checks = evaluate(results)
    write(HERE / "result.json", {"frozen": receipt(anchor), "coverage": coverage, "cohorts": results,
                                 "checks": checks, "advance": all(checks.values()),
                                 "native_factor_analysis_runs": len(results) * len(MODELS), "funded_accounts": 0})
    print("advance", all(checks.values()), flush=True)


if __name__ == "__main__":
    main()
