"""Test the weekend reversal at a fixed civil-time anchor and a matched weekday."""

from datetime import date, timedelta
from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, PLANS as RECENT, Registry, checked, loaded_bars,
    native_review, read, receipt, write,
)


EARLY = (FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
         / "annual_2024/registrations/original-plan.json")
PLANS = {"2024": EARLY, **RECENT}
DAY = pd.Timedelta(days=1)
ZONE = "America/Chicago"
EXPANSION_WEEKEND = date(2026, 5, 31)
BETA_DAYS = 60
CANDIDATE = "core_crypto_weekend_residual"
CONTROL = "core_crypto_weekend_raw"
FACTORS = (CANDIDATE, CONTROL)


def in_utc(day, hour):
    return (pd.Timestamp(day) + pd.Timedelta(hours=hour)).tz_localize(ZONE).tz_convert("UTC")


def anchors(start, stop):
    sundays = pd.date_range(start.date(), stop.date(), freq="W-SUN")
    records = []
    for day in sundays:
        sunday = day.date()
        close = in_utc(sunday - timedelta(days=2), 16)
        reopen = in_utc(sunday, 17)
        elapsed = reopen - close
        assert elapsed in {pd.Timedelta(hours=h) for h in (48, 49, 50)}
        regime = "post" if sunday >= EXPANSION_WEEKEND else "pre"
        if start <= reopen and reopen + DELAY + DAY <= stop:
            records.append({"anchor": reopen, "start": close, "kind": "weekend", "regime": regime,
                            "elapsed_hours": int(elapsed.total_seconds() / 3600), "matching_sunday": sunday.isoformat()})
        weekday = in_utc(sunday - timedelta(days=3), 17)
        if sunday != EXPANSION_WEEKEND and start <= weekday and weekday + DELAY + DAY <= stop:
            records.append({"anchor": weekday, "start": weekday - elapsed, "kind": "weekday", "regime": regime,
                            "elapsed_hours": int(elapsed.total_seconds() / 3600), "matching_sunday": sunday.isoformat()})
    return pd.DataFrame(records).set_index("anchor").sort_index()


def log_daily(plan, files, pair, calendar):
    prices = loaded_bars(plan, files, pair, "1d", "close")
    end_times = prices.index + DAY
    assert end_times.equals(end_times.normalize())
    return np.log(prices.set_axis(end_times).reindex(calendar)).diff()


def log_hours(plan, files, pair):
    sampled = loaded_bars(plan, files, pair, "1h", "close")
    assert sampled.index.equals(sampled.index.floor("h"))
    return np.log(sampled.set_axis(sampled.index + pd.Timedelta(hours=1)))


def observed_log_changes(series, grid):
    left = series.reindex(pd.DatetimeIndex(grid["start"])).set_axis(grid.index)
    right = series.reindex(grid.index)
    return right - left, right


def beta_match(asset, btc, beta, cutoff):
    period = pd.date_range(cutoff - (BETA_DAYS - 1) * DAY, cutoff, freq="D")
    sample = pd.concat([asset.reindex(period), btc.reindex(period)], axis=1)
    if sample.isna().any(axis=None) or sample.iloc[:, 1].std() <= 0:
        return False
    matrix = np.column_stack([np.ones(BETA_DAYS), sample.iloc[:, 1].to_numpy()])
    slope = np.linalg.lstsq(matrix, sample.iloc[:, 0], rcond=None)[0][1]
    np.testing.assert_allclose(beta.at[cutoff], slope, rtol=0, atol=1e-10)
    return True


def window(plan):
    start, stop = map(pd.Timestamp, (plan["start"], plan["comparison_end"]))
    times = anchors(start, stop)
    schedule = read(checked(plan["historical_schedule"]))["days"]
    coins = sorted(set(plan["pairs"]) - {BTC})
    days = times.index.strftime("%Y-%m-%d")
    for day in set(days):
        daily = schedule[day]
        assert len(daily["pairs"]) == len(set(daily["pairs"])) == 80
        assert pd.Timestamp(daily["latest_input_close"]) < pd.Timestamp(day, tz="UTC")
    pool = pd.DataFrame([dict.fromkeys(schedule[day]["pairs"], True) for day in days],
                        index=times.index).reindex(columns=coins).eq(True)
    files = read(checked(plan["data_receipts"]))
    starts = pd.DatetimeIndex(times["start"]).normalize()
    calendar = pd.date_range(starts.min() - (BETA_DAYS + 1) * DAY, starts.max(), freq="D")
    btc_day = log_daily(plan, files, BTC, calendar)
    btc_var = btc_day.rolling(BETA_DAYS).var()
    btc_move, _ = observed_log_changes(log_hours(plan, files, BTC), times)
    aligned, raw, closes = {}, {}, {}
    independent = 0
    mid = starts[len(starts) // 2]
    for pair in coins:
        asset_day = log_daily(plan, files, pair, calendar)
        fit = asset_day.rolling(BETA_DAYS).cov(btc_day).div(btc_var.where(btc_var > 0))
        prefix = asset_day.loc[:mid].rolling(BETA_DAYS).cov(btc_day.loc[:mid]).div(
            btc_var.loc[:mid].where(btc_var.loc[:mid] > 0),
        )
        pd.testing.assert_series_equal(fit.loc[:mid], prefix, check_exact=True)
        independent += beta_match(asset_day, btc_day, fit, mid)
        beta = fit.reindex(starts).set_axis(times.index)
        local, end = observed_log_changes(log_hours(plan, files, pair), times)
        residual = local - beta * btc_move
        mask = pool[pair] & residual.notna()
        aligned[pair], raw[pair], closes[pair] = (residual.where(mask), local.where(mask), end.where(mask))
    common = pd.DataFrame(aligned).count(axis=1).ge(16)
    selected = times.index[common]
    panel = {key: pd.DataFrame(rows).loc[selected] for key, rows in {
        "close": closes, "residual": aligned, "raw_return": raw,
    }.items()}
    quotes = {}
    for pair in coins:
        if panel["close"][pair].notna().any():
            traded = loaded_bars(plan, files, pair, "5m", "open")
            opening = traded.reindex(selected + DELAY).set_axis(selected)
            closing = traded.reindex(selected + DELAY + DAY).set_axis(selected)
            quotes[pair] = closing.div(opening).sub(1)
    target = pd.DataFrame(quotes, index=selected).reindex(columns=coins).where(panel["close"].notna())
    return panel, target, times.loc[selected], {
        "total_schedule_clocks": len(times), "qualified_clocks": len(selected),
        "independent_ols_checks": independent, "beta_prefix_checks": len(coins),
        "weekend_cme_calendar_is_civil_time_proxy": True,
    }


def tails(scores, labels):
    outcomes = {n: [] for n in FACTORS}
    valid = []
    for clock, observed in labels.iterrows():
        picked = {n: observed.loc[x.loc[clock].nlargest(4, keep="first").index].to_numpy()
                  for n, x in scores.items()}
        if not all(len(values) == 4 and np.isfinite(values).all() for values in picked.values()):
            continue
        valid.append(clock.isoformat())
        for n, values in picked.items():
            outcomes[n].extend(values)
    by_cost = {}
    for bps in (15, 8):
        fee = bps / 1e4
        by_cost[str(bps)] = {}
        for name, values in outcomes.items():
            net = (1 + np.asarray(values)) * (1 - fee) / (1 + fee) - 1
            by_cost[str(bps)][name] = {
                "n": len(net), "mean": float(net.mean()), "up_5pct": float((net >= .05).mean()),
                "down_5pct": float((net <= -.05).mean()),
            } if len(net) else None
    return {"both_models_matched": valid, "by_cost": by_cost}


def evaluate(native, outcomes):
    candidate, control = native[CANDIDATE], native[CONTROL]
    pooled = candidate["weekend_full"]
    all_positive = all(candidate[f"weekend_{year}"]["ic_mean"] > 0 for year in ("2024", "2025"))
    gates = {
        "native_all_ok": all(x["status"] == "ok" for rows in native.values() for x in rows.values()),
        "adequate_pre_count": sum(len(outcomes[x]["both_models_matched"]) for x in
                                  ("weekend_2024", "weekend_2025", "weekend_2026_pre")) >= 80,
        "adequate_post_count": len(outcomes["weekend_2026_post"]["both_models_matched"]) >= 16,
        "pooled_ic": pooled["ic_mean"] > max(.03, control["weekend_full"]["ic_mean"],
                                              candidate["weekday_full"]["ic_mean"]),
        "ir": pooled["ir"] > .50, "positive_share": pooled["ic_positive_ratio"] > .55,
        "both_prior_years_positive": all_positive,
        "post_ic": candidate["weekend_2026_post"]["ic_mean"] > .03,
    }
    for cost, rows in outcomes["weekend_2026_post"]["by_cost"].items():
        a, b = rows[CANDIDATE], rows[CONTROL]
        gates[f"post_tails_{cost}bp"] = a is not None and a["mean"] > 0 and (
            a["up_5pct"] > b["up_5pct"] and a["down_5pct"] <= b["down_5pct"]
        )
    return gates


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    zoo = HERE / "zoo"
    sources = [HERE / "protocol.json", Path(__file__), *PLANS.values(),
               HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
               AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
               AGENT / "src/tools/factor_analysis_tool.py", *sorted((zoo / "core").glob("*.py"))]
    write(HERE / "freeze.json", {"source_files": [receipt(p) for p in sources],
                                 "diagnostic_results_observed_at_freeze": False})
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    segments, coverage = {}, {}
    for year, path in PLANS.items():
        inputs, labels, clocks, coverage[year] = window(read(path))
        scores = {n: registry.compute(n, inputs) for n in FACTORS}
        assert all(frame.notna().equals(inputs["close"].notna()) for frame in scores.values())
        clocks.to_csv(output / f"{year}_clocks.csv.gz", compression="gzip")
        for kind in ("weekend", "weekday"):
            groups = (("pre", "post") if year == "2026" else ("pre",))
            for regime in groups:
                mask = clocks.kind.eq(kind) & clocks.regime.eq(regime)
                label = f"{kind}_{year}" if year != "2026" else f"{kind}_{year}_{regime}"
                segments[label] = ({n: x.loc[mask] for n, x in scores.items()}, labels.loc[mask])
        print(year, coverage[year], flush=True)
    for kind in ("weekend", "weekday"):
        group = [data for name, data in segments.items() if name.startswith(kind + "_")]
        segments[f"{kind}_full"] = (
            {n: pd.concat([x[0][n] for x in group]).sort_index(axis=1) for n in FACTORS},
            pd.concat([x[1] for x in group]).sort_index(axis=1),
        )
    stats, results = {n: {} for n in FACTORS}, {}
    for label, (scores, target) in segments.items():
        file = output / f"{label}_labels.csv.gz"
        target.to_csv(file, compression="gzip")
        for n, values in scores.items():
            stats[n][label] = native_review(output / n / label, values, file)
        results[label] = tails(scores, target)
    checks = evaluate(stats, results)
    write(HERE / "result.json", {"native": stats, "tails": results, "coverage": coverage, "checks": checks,
                                 "native_factor_analysis_runs": len(segments) * len(FACTORS),
                                 "advance": all(checks.values()), "funded_accounts": 0, "orders_enabled": False})
    print("advance", all(checks.values()), flush=True)


if __name__ == "__main__":
    main()
