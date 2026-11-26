"""Test a frozen relative-volatility discount on observed negative funding."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, HOUR, PLANS, Registry, checked, loaded_bars, native_review,
    read, receipt, symbol_file, write,
)
from perp_funding_weakness_20261126_v1.study import DAY, funding_sums


CANDIDATE = "core_crypto_funding_drag"
CONTROLS = ("core_crypto_negative_funding", "core_crypto_relative_rms")
FACTORS = (CANDIDATE, *CONTROLS)


def realized_volatility(close):
    squared = np.log(close).diff().pow(2)
    fast = np.sqrt(squared.rolling(24).mean())
    slow = np.sqrt(squared.rolling(168).mean())
    return fast.div(slow.where(slow > 0)).where(fast > 0)


def load_window(plan):
    start = pd.Timestamp(plan["start"])
    end = pd.Timestamp(plan["comparison_end"])
    dates = pd.date_range(start, end - DAY - DELAY, freq="D")
    all_dates = dates.append(pd.DatetimeIndex([dates[-1] + DAY]))
    hourly = pd.date_range(start - 168 * HOUR, end, freq="h")
    schedule = read(checked(plan["historical_schedule"]))["days"]
    for date in dates:
        entry = schedule[date.date().isoformat()]
        assert len(set(entry["pairs"])) == 80
        assert pd.Timestamp(entry["latest_input_close"]) < date
    pool = [schedule[date.date().isoformat()]["pairs"] for date in dates]
    pairs = sorted(set().union(*pool) - {BTC})
    members = pd.DataFrame([dict.fromkeys(names, True) for names in pool],
                           index=dates).reindex(columns=pairs).eq(True)
    hashes = read(checked(plan["data_receipts"]))
    rates, prices, ratios = {}, {}, {}
    formula_checks = 0
    boundary = dates[len(dates) // 2]
    for pair in pairs:
        name = symbol_file(pair, "1h").replace("-1h-futures", "-1h-funding_rate")
        funding_file = checked({"path": str(Path(plan["datadir"]) / name), "sha256": hashes[name]})
        releases = pd.read_feather(funding_file, columns=["date", "funding_rate"])
        amounts = pd.Series(funding_sums(releases, all_dates), index=all_dates)
        trade = loaded_bars(plan, hashes, pair, "1h", "close")
        assert trade.index.equals(trade.index.floor("h"))
        close = trade.set_axis(trade.index + HOUR).reindex(hourly)
        ratio = realized_volatility(close)
        past = realized_volatility(close.loc[:boundary])
        pd.testing.assert_series_equal(past, ratio.loc[:boundary], check_exact=True)
        settled = releases.date + HOUR
        observed = amounts.loc[boundary]
        if np.isfinite(observed):
            selected = releases.loc[(settled > boundary - DAY) & (settled <= boundary), "funding_rate"]
            np.testing.assert_allclose(observed, selected.sum(), rtol=0, atol=1e-15)
            formula_checks += 1
        prices[pair], rates[pair], ratios[pair] = close.loc[dates], amounts, ratio.loc[dates]
    funding = pd.DataFrame(rates)
    price = pd.DataFrame(prices)
    rv = pd.DataFrame(ratios)
    now = funding.loc[dates]
    support = members & now.lt(0) & rv.gt(0) & price.notna()
    valid = dates[support.sum(axis=1).ge(12)]
    features = {key: values.where(support).loc[valid] for key, values in {
        "close": price, "pressure": -now, "volatility_ratio": rv,
    }.items()}
    targets = {}
    for pair in pairs:
        if features["close"][pair].notna().any():
            quotes = loaded_bars(plan, hashes, pair, "5m", "open")
            assert quotes.index.equals(quotes.index.floor("5min"))
            buy = quotes.reindex(valid + DELAY).set_axis(valid)
            sell = quotes.reindex(valid + DAY + DELAY).set_axis(valid)
            targets[pair] = sell.div(buy).sub(1)
    labels = pd.DataFrame(targets, index=valid).reindex(columns=pairs).where(support.loc[valid])
    future_funding = funding.shift(-1).loc[valid].where(support.loc[valid])
    return features, labels, future_funding, {
        "daily_clocks": len(dates), "qualified_clocks": len(valid), "pool_pair_count": len(pairs),
        "tested_source_cutoff": end.isoformat(), "causal_volatility_prefixes": len(pairs),
        "independent_funding_sum_checks": formula_checks,
    }


def tails(scores, labels, future):
    prices = {name: [] for name in FACTORS}
    normalizes = {name: [] for name in FACTORS}
    valid_dates = []
    for date, returns in labels.iterrows():
        choices = {name: values.loc[date].nlargest(4, keep="first").index
                   for name, values in scores.items()}
        traded = {name: returns.loc[pairs].to_numpy() for name, pairs in choices.items()}
        if not all(len(outcomes) == 4 and np.isfinite(outcomes).all()
                   for outcomes in traded.values()):
            continue
        valid_dates.append(date.isoformat())
        for name, outcome in traded.items():
            prices[name].extend(outcome)
            normalizes[name].extend(future.loc[date, choices[name]].dropna().ge(0))
    outcomes = {}
    for bps in (15, 8):
        cost = bps / 1e4
        outcomes[str(bps)] = {}
        for name, rows in prices.items():
            values = (1 + np.asarray(rows)) * (1 - cost) / (1 + cost) - 1
            outcomes[str(bps)][name] = {
                "price_labels": len(values), "mean": float(values.mean()),
                "up_5pct": float((values >= .05).mean()), "down_5pct": float((values <= -.05).mean()),
            } if len(values) else None
    normalization = {name: {"observable": len(rows), "nonnegative_next_funding": sum(rows)}
                     for name, rows in normalizes.items()}
    return {"paired_clocks": valid_dates, "costs": outcomes, "funding_normalization": normalization}


def decision(metrics, outcomes):
    summary = metrics[CANDIDATE]["full"]
    control_ic = [metrics[name]["full"]["ic_mean"] for name in CONTROLS]
    gates = {
        "native_calls_ok": all(row["status"] == "ok" for reports in metrics.values()
                               for row in reports.values()),
        "enough_dates": len(outcomes["full"]["paired_clocks"]) >= 60
        and all(len(outcomes[year]["paired_clocks"]) >= 30 for year in PLANS),
        "full_ic": summary["ic_mean"] > max(.03, *control_ic),
        "ir": summary["ir"] > .5, "positive_ic_share": summary["ic_positive_ratio"] > .55,
        "positive_each_year": all(metrics[CANDIDATE][year]["ic_mean"] > 0 for year in PLANS),
    }
    for cost, results in outcomes["full"]["costs"].items():
        row = results[CANDIDATE]
        gates[f"{cost}bp_tails"] = row is not None and row["mean"] > 0 and all(
            row["mean"] > results[other]["mean"] and row["up_5pct"] > results[other]["up_5pct"]
            and row["down_5pct"] <= results[other]["down_5pct"] for other in CONTROLS
        )
    return gates


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    zoo = HERE / "zoo"
    inputs = [HERE / "protocol.json", Path(__file__), *PLANS.values(),
              HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
              HERE.parent / "perp_funding_weakness_20261126_v1/study.py",
              HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
              AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
              AGENT / "src/tools/factor_analysis_tool.py", *sorted((zoo / "core").glob("*.py"))]
    plans = {year: read(path) for year, path in PLANS.items()}
    write(HERE / "freeze.json", {
        "sources": [receipt(path) for path in inputs], "observed_before_freeze": False,
        "annual_inputs": {year: {k: plan[k] for k in ("data_receipts", "historical_schedule")}
                          for year, plan in plans.items()},
    })
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    forecasts, returns, funding, details = {}, {}, {}, {}
    for year, plan in plans.items():
        factors, returns[year], funding[year], details[year] = load_window(plan)
        forecasts[year] = {name: registry.compute(name, factors) for name in FACTORS}
        presence = factors["pressure"].notna()
        assert all(values.notna().equals(presence) for values in forecasts[year].values())
        print(year, details[year]["qualified_clocks"], "clocks", flush=True)
    forecasts["full"] = {name: pd.concat([forecasts[year][name] for year in plans]).sort_index(axis=1)
                         for name in FACTORS}
    returns["full"] = pd.concat(list(returns.values())).sort_index(axis=1)
    funding["full"] = pd.concat(list(funding.values())).sort_index(axis=1)
    stats, outcome = {name: {} for name in FACTORS}, {}
    for year, quotes in returns.items():
        csv = output / f"{year}_labels.csv.gz"
        quotes.to_csv(csv, compression="gzip")
        for name in FACTORS:
            stats[name][year] = native_review(output / name / year, forecasts[year][name], csv)
        outcome[year] = tails(forecasts[year], quotes, funding[year])
    gates = decision(stats, outcome)
    write(HERE / "result.json", {
        "native_predictions": stats, "tails": outcome, "input_quality": details, "gates": gates,
        "advance": all(gates.values()), "native_factor_analysis_calls": 9,
        "funded_accounts": 0, "orders_enabled": False,
    })
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
