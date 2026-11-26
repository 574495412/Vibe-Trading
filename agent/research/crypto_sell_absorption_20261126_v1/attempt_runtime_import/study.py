"""Measure relative price absorption under aggressive selling."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, HOUR, Registry, checked, loaded_bars, native_review, read, receipt, write,
)
sys.path.insert(0, str(FT))
from research.crypto.nfi40_account_admission_20261117_v1.account_audit import stats_from
from research.crypto.nfi80_extended_windows_20261126_v1 import annual_inputs


BASE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
PLANS = {year: BASE / f"annual_{year}/registrations/original-plan.json" for year in ("2024", "2025")}
NFI = BASE / "bounded_native_blocks/annual_original_15bp"
FIT = 720
HOLD = 4 * HOUR
CANDIDATE = "core_crypto_sell_absorption"
CONTROLS = ("core_crypto_sell_flow", "core_crypto_hour_reversal")
FACTORS = (CANDIDATE, *CONTROLS)


def hourly_flow(root, symbol, year, start, stop):
    case = read(root / "pairs" / f"{symbol}.json")
    monthly = [row for row in case["archives"] if row["family"] == "klines"
               and row["interval"] == "5m" and row["month"] <= f"{year}-12"]
    blocks = []
    for source in monthly:
        raw = annual_inputs.load_csv(source)
        if str(raw.iloc[0, 0]) == "open_time":
            raw = raw.iloc[1:]
        stamps = pd.to_numeric(raw[0], errors="raise").astype("int64")
        dates = pd.to_datetime(stamps, unit="us" if stamps.iloc[0] > 10 ** 14 else "ms", utc=True)
        values = raw[[7, 10]].apply(pd.to_numeric, errors="raise").astype("float64")
        values.columns = ["quote", "taker"]
        values.index = pd.DatetimeIndex(dates)
        blocks.append(values.loc[(values.index >= start) & (values.index < stop)])
    bars = pd.concat(blocks)
    assert len(bars) and bars.index.is_unique and bars.index.is_monotonic_increasing
    assert bars.index.equals(bars.index.floor("5min"))
    assert np.isfinite(bars).all(axis=None) and bars.ge(0).all(axis=None)
    assert (bars.taker <= bars.quote + 1e-8 + 1e-10 * bars.quote).all()
    groups = bars.resample("h")
    size = groups.size()
    totals = groups[["quote", "taker"]].sum()
    ratio = 2 * totals.taker.div(totals.quote.where(totals.quote > 0)) - 1
    return ratio.where(size.eq(12)).set_axis(totals.index + HOUR), len(monthly)


def drivers(x, y):
    moments_x = x.rolling(FIT)
    moments_y = y.rolling(FIT)
    cov = moments_x.cov(y).shift(1)
    xvar = moments_x.var().shift(1)
    yvar = moments_y.var().shift(1)
    beta = cov.div(xvar.where(xvar > 0))
    intercept = moments_y.mean().shift(1) - beta * moments_x.mean().shift(1)
    res_var = yvar - beta * cov
    residual = (y - intercept - beta * x).div(np.sqrt(res_var.where(res_var > 0)))
    reversal = -y.div(np.sqrt(yvar.where(yvar > 0)))
    return beta, residual, reversal


def manual_fit(x, y, beta, residual, boundary):
    grid = pd.date_range(boundary - FIT * HOUR, boundary - HOUR, freq="h")
    inputs = x.loc[grid].to_numpy()
    output = y.loc[grid].to_numpy()
    if not (np.isfinite(inputs).all() and np.isfinite(output).all() and np.isfinite(x.at[boundary])
            and np.isfinite(y.at[boundary])):
        return False
    design = np.column_stack([np.ones(FIT), inputs])
    coef = np.linalg.lstsq(design, output, rcond=None)[0]
    scale = np.std(output - design @ coef, ddof=1)
    if scale == 0:
        return False
    score = (y.at[boundary] - coef[0] - coef[1] * x.at[boundary]) / scale
    np.testing.assert_allclose([beta.at[boundary], residual.at[boundary]], [coef[1], score],
                               rtol=0, atol=1e-9)
    return True


def load_window(post, year):
    plan = read(post)
    source_dir = post.parent.parent
    start, end = pd.Timestamp(plan["start"]), pd.Timestamp(plan["comparison_end"])
    hist = pd.date_range(start - (FIT + 2) * HOUR, end, freq="h")
    decisions = pd.date_range(start, end - HOLD - DELAY, freq="4h")
    boundary = decisions[len(decisions) // 2]
    schedule = read(checked(plan["historical_schedule"]))["days"]
    for day in set(decisions.strftime("%Y-%m-%d")):
        item = schedule[day]
        assert len(set(item["pairs"])) == 80 and pd.Timestamp(item["latest_input_close"]) < pd.Timestamp(day, tz="UTC")
    pairs = sorted(set(plan["pairs"]) - {BTC})
    memberships = pd.DataFrame(
        [dict.fromkeys(schedule[day]["pairs"], True) for day in decisions.strftime("%Y-%m-%d")],
        index=decisions,
    ).reindex(columns=pairs).eq(True)
    price, absorption, flow, reversal = {}, {}, {}, {}
    regressions, archives = 0, 0
    fingerprints = read(checked(plan["data_receipts"]))
    for pair in pairs:
        symbol = pair.split(":")[0].replace("/", "")
        activity, verified_months = hourly_flow(source_dir, symbol, year, hist[0], end)
        hours = loaded_bars(plan, fingerprints, pair, "1h", "close")
        hourly = hours.set_axis(hours.index + HOUR).reindex(hist)
        taker = activity.reindex(hist)
        logmoves = np.log(hourly).diff().where(taker.notna())
        exposure = taker.where(logmoves.notna())
        beta, fit, pullback = drivers(exposure, logmoves)
        prefix = drivers(exposure.loc[:boundary], logmoves.loc[:boundary])
        pd.testing.assert_series_equal(prefix[1], fit.loc[:boundary], check_exact=True)
        regressions += manual_fit(exposure, logmoves, beta, fit, boundary)
        cap = (exposure.le(-.05) & beta.gt(0) & fit.notna()).loc[decisions] & memberships[pair]
        price[pair] = hourly.loc[decisions].where(cap)
        absorption[pair] = fit.loc[decisions].where(cap)
        flow[pair] = -exposure.loc[decisions].where(cap)
        reversal[pair] = pullback.loc[decisions].where(cap)
        archives += verified_months
    pressure = pd.DataFrame(flow)
    acceptable = pressure.count(axis=1).ge(12)
    panel = {key: pd.DataFrame(rows).loc[acceptable] for key, rows in {
        "close": price, "absorption": absorption, "sell_flow": flow, "scaled_reversal": reversal,
    }.items()}
    clocks = decisions[acceptable]
    labels = {}
    for pair in pairs:
        if not panel["close"][pair].notna().any():
            continue
        traded = loaded_bars(plan, fingerprints, pair, "5m", "open")
        buy = traded.reindex(clocks + DELAY).set_axis(clocks)
        sell = traded.reindex(clocks + DELAY + HOLD).set_axis(clocks)
        labels[pair] = sell.div(buy).sub(1)
    quotes = pd.DataFrame(labels, index=clocks).reindex(columns=pairs).where(panel["close"].notna())
    return panel, quotes, {
        "observed_decision_clocks": len(clocks), "source_5m_archives_verified": archives,
        "prefix_recomputations": len(pairs), "independent_regressions": regressions,
        "calendar_end": end.isoformat(),
    }


def top_four(scores, labels):
    rows = {name: [] for name in FACTORS}
    accepted = []
    for clock, outcomes in labels.iterrows():
        ranked = {name: series.loc[clock].nlargest(4, keep="first").index
                  for name, series in scores.items()}
        prices = {name: outcomes.loc[pairs].to_numpy() for name, pairs in ranked.items()}
        if not all(len(r) == 4 and np.isfinite(r).all() for r in prices.values()):
            continue
        accepted.append(clock.isoformat())
        for name, price in prices.items():
            rows[name].extend(price)
    results = {}
    for bps in (15, 8):
        fee = bps / 1e4
        stats = {}
        for name, values in rows.items():
            label = (1 + np.asarray(values)) * (1 - fee) / (1 + fee) - 1
            stats[name] = {"n": len(label), "mean": float(label.mean()),
                           "up_5pct": float((label >= .05).mean()),
                           "down_5pct": float((label <= -.05).mean())}
        results[str(bps)] = stats
    return {"paired_clocks": accepted, "by_cost": results}


def nfi_trade_diagnostic(scores, artifacts):
    source = stats_from(checked(artifacts["archive"]))
    equity = pd.read_parquet(checked(artifacts["equity"])).set_index("date").marked_equity
    calls = {(row["pair"], pd.Timestamp(row["time"])) for row in read(checked(artifacts["calls"]))
             if row["accepted"] and row["inside_current_pool"]}
    original_longs, found = 0, []
    for trade in source["trades"]:
        if trade["exit_reason"] == "force_exit" or trade["is_short"]:
            continue
        original_longs += 1
        first = next(row for row in trade["orders"] if row["ft_is_entry"])
        fill = pd.Timestamp(first["order_filled_timestamp"], unit="ms", tz="UTC")
        if (trade["pair"], fill) not in calls:
            continue
        time = (fill - DELAY).floor("4h")
        pair = trade["pair"]
        view = scores[CANDIDATE]
        if time not in view.index or pair not in view.columns or pd.isna(view.at[time, pair]):
            continue
        past_equity = equity.at[fill - DELAY]
        assert np.isfinite(past_equity) and past_equity > 0
        found.append({
            "pair": pair, "decision": time.isoformat(), "fill": fill.isoformat(),
            "raw_net_usdt": trade["profit_abs"], "net_fraction_of_prior_equity": trade["profit_abs"] / past_equity,
            "selected": {name: bool(frame.at[time, pair] >= frame.loc[time].median())
                         for name, frame in scores.items()},
        })
    stats = {}
    for name in FACTORS:
        values = np.asarray([row["net_fraction_of_prior_equity"] for row in found if row["selected"][name]])
        stats[name] = {"selected": len(values), "wins_1pct": int((values >= .01).sum()),
                       "losses_1pct": int((values <= -.01).sum()),
                       "mean": float(values.mean()) if len(values) else None}
    return {"original_natural_longs": original_longs, "common_supported_longs": len(found),
            "matched_candidate_and_controls": stats, "rows": found, "new_account": False}


def evaluate(native, tails):
    result = native[CANDIDATE]["full"]
    checks = {
        "sample_size": all(len(tails[year]["paired_clocks"]) >= 40 for year in PLANS),
        "ic_level_and_controls": result["ic_mean"] > max(0.03, *(native[name]["full"]["ic_mean"] for name in CONTROLS)),
        "ir": result["ir"] > .50, "positive_ic_share": result["ic_positive_ratio"] > .55,
        "both_years_positive": all(native[CANDIDATE][year]["ic_mean"] > 0 for year in PLANS),
        "native_ok": all(row["status"] == "ok" for rows in native.values() for row in rows.values()),
    }
    for bps, table in tails["full"]["by_cost"].items():
        row = table[CANDIDATE]
        checks[f"tails_{bps}bp"] = row["mean"] > 0 and all(
            row["mean"] > table[name]["mean"] and row["up_5pct"] > table[name]["up_5pct"]
            and row["down_5pct"] <= table[name]["down_5pct"] for name in CONTROLS
        )
    return checks


def main():
    root = HERE / "diagnostics"
    root.mkdir(exist_ok=False)
    nfi_summary = NFI / "account_reconciled.json"
    native = read(nfi_summary)
    assert native["five_minute_nav_reconciliation"]["passed"]
    sources = {checked(row).suffix: row for row in native["sources"]}
    nfi = {"archive": sources[".zip"], "equity": sources[".parquet"],
           "calls": receipt(NFI / "account/initial_entry_checks.json"), "account": receipt(nfi_summary)}
    pinned = [HERE / "protocol.json", Path(__file__), *PLANS.values(), Path(annual_inputs.__file__),
              HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
              AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
              AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py"))]
    write(HERE / "freeze.json", {
        "sources": [receipt(p) for p in pinned], "nfi_original": nfi,
        "archive_indices": {year: receipt(path.parent.parent / "intake_progress.json") for year, path in PLANS.items()},
        "specific_economic_results_known_at_freeze": False,
    })
    owner = Registry(zoo_root=HERE / "zoo")
    assert set(owner.list()) == set(FACTORS) and not owner.health()["failed"], owner.health()
    scores, labels, coverage = {}, {}, {}
    for year, p in PLANS.items():
        panel, labels[year], coverage[year] = load_window(p, year)
        scores[year] = {name: owner.compute(name, panel) for name in FACTORS}
        mask = panel["close"].notna()
        assert all(s.notna().equals(mask) for s in scores[year].values())
        print(year, coverage[year], flush=True)
    scores["full"] = {name: pd.concat([scores[year][name] for year in PLANS]).sort_index(axis=1) for name in FACTORS}
    labels["full"] = pd.concat(list(labels.values())).sort_index(axis=1)
    results, tails = {name: {} for name in FACTORS}, {}
    for period, prices in labels.items():
        csv = root / f"{period}_labels.csv.gz"
        prices.to_csv(csv, compression="gzip")
        for name, values in scores[period].items():
            results[name][period] = native_review(root / name / period, values, csv)
        tails[period] = top_four(scores[period], prices)
    gates = evaluate(results, tails)
    write(HERE / "result.json", {
        "native_metrics": results, "tails": tails, "coverage": coverage,
        "actual_NFI_entry_diagnostic": nfi_trade_diagnostic(scores["2025"], nfi),
        "checks": gates, "advance": all(gates.values()), "native_factor_analysis_runs": 9,
        "funded_accounts": 0, "orders_enabled": False,
    })
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
