"""Compare spot leadership weighting and price controls under the native registry."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import (
    AGENT, BTC, DELAY, FT, HOUR, PLANS, Registry, checked, loaded_bars, native_review,
    price_input, read, receipt, write,
)


SPOT = FT / "research/crypto/spot_baseline_20261105_v003/plan-long.json"
CANDIDATE = "core_crypto_spot_lead"
CONTROLS = ("core_crypto_spot_gap", "core_crypto_spot_move")
FACTORS = (CANDIDATE, *CONTROLS)
FIT_HOURS = 720
HOLD = 4 * HOUR


def spot_series(spot, inventory, future):
    pair, settle = future.split(":")
    assert settle == "USDT" and pair in spot["pairs"]
    name = pair.replace("/", "_") + "-1h.feather"
    frame = price_input(checked({"path": str(Path(spot["datadir"]) / name),
                                 "sha256": inventory[name]}), ["close", "volume"])
    assert frame.index.equals(frame.index.floor("h"))
    valid = frame.close.where(np.isfinite(frame.close) & frame.close.gt(0) & frame.volume.gt(0))
    return valid.set_axis(valid.index + HOUR)


def lead_fit(spot, perp):
    earlier_spot = spot.shift(1)
    earlier_perp = perp.shift(1)
    spot_leads = earlier_spot.rolling(FIT_HOURS).corr(perp, pairwise=False)
    perp_leads = earlier_perp.rolling(FIT_HOURS).corr(spot, pairwise=False)
    return (spot_leads - perp_leads).shift(1)


def fit_check(spot, perp, estimates, boundary):
    pd.testing.assert_frame_equal(
        lead_fit(spot.loc[:boundary], perp.loc[:boundary]), estimates.loc[:boundary], check_exact=True,
    )
    known = estimates.loc[boundary].dropna()
    assert len(known) >= 8
    for pair, estimate in known.items():
        clocks = pd.date_range(boundary - FIT_HOURS * HOUR, boundary - HOUR, freq="h")
        lag = clocks - HOUR
        spot_first = np.corrcoef(spot.loc[lag, pair], perp.loc[clocks, pair])[0, 1]
        perp_first = np.corrcoef(perp.loc[lag, pair], spot.loc[clocks, pair])[0, 1]
        np.testing.assert_allclose(estimate, spot_first - perp_first, rtol=0, atol=1e-10)
    return len(known)


def load_window(spot, perp):
    spot_manifest = read(checked(spot["data_receipts"]))
    perp_manifest = read(checked(perp["data_receipts"]))
    schedule = read(checked(perp["historical_schedule"]))["days"]
    start = pd.Timestamp(perp["start"])
    end = min(pd.Timestamp(spot["comparison_end"]), pd.Timestamp(perp["comparison_end"]))
    hourly = pd.date_range(start - (FIT_HOURS + 2) * HOUR, end, freq="h")
    clocks = pd.date_range(start, end - HOLD - DELAY, freq="4h")
    days = clocks.strftime("%Y-%m-%d")
    for day in set(days):
        row = schedule[day]
        assert len(row["pairs"]) == len(set(row["pairs"])) == 80
        assert pd.Timestamp(row["latest_input_close"]) < pd.Timestamp(day, tz="UTC")
    spot_names = {pair + ":USDT" for pair in spot["pairs"]}
    universe = set().union(*(set(schedule[day]["pairs"]) for day in set(days)))
    pairs = sorted((spot_names & universe & set(perp["pairs"])) - {BTC})
    assert len(pairs) >= 16
    members = pd.DataFrame([dict.fromkeys(schedule[day]["pairs"], True) for day in days],
                           index=clocks).reindex(columns=pairs).eq(True)
    spot_prices, perp_prices = {}, {}
    for pair in pairs:
        spot_prices[pair] = spot_series(spot, spot_manifest, pair).reindex(hourly)
        perpetual = loaded_bars(perp, perp_manifest, pair, "1h", "close")
        assert perpetual.index.equals(perpetual.index.floor("h"))
        perp_prices[pair] = perpetual.set_axis(perpetual.index + HOUR).reindex(hourly)
    close_s = pd.DataFrame(spot_prices)
    close_p = pd.DataFrame(perp_prices)
    returns_s, returns_p = np.log(close_s).diff(), np.log(close_p).diff()
    estimates = lead_fit(returns_s, returns_p)
    independently_checked = fit_check(returns_s, returns_p, estimates, clocks[len(clocks) // 2])
    spot_return = returns_s.loc[clocks]
    gap = spot_return - returns_p.loc[clocks]
    weight = estimates.loc[clocks].clip(lower=0)
    available = members & gap.notna() & weight.notna()
    decisions = clocks[available.sum(axis=1).ge(16)]
    features = {key: frame.where(available).loc[decisions] for key, frame in {
        "close": close_p.loc[clocks], "gap": gap, "lead_positive": weight,
        "spot_return": spot_return,
    }.items()}
    returns = {}
    for pair in pairs:
        if not available.loc[decisions, pair].any():
            continue
        opens = loaded_bars(perp, perp_manifest, pair, "5m", "open")
        assert opens.index.equals(opens.index.floor("5min"))
        enter = opens.reindex(decisions + DELAY).set_axis(decisions)
        exit_ = opens.reindex(decisions + DELAY + HOLD).set_axis(decisions)
        returns[pair] = exit_.div(enter).sub(1)
    labels = pd.DataFrame(returns, index=decisions).reindex(columns=pairs).where(available.loc[decisions])
    positive, total = int(weight.where(available).gt(0).sum().sum()), int(available.sum().sum())
    return features, labels, {
        "first_decision": decisions[0].isoformat(), "source_cutoff": end.isoformat(),
        "last_decision": decisions[-1].isoformat(), "decisions": len(decisions), "pairs": pairs,
        "positive_spot_lead_share": positive / total, "independent_correlation_checks": independently_checked,
    }


def tails(scores, labels):
    trades = {name: {side: [] for side in ("long", "short")} for name in FACTORS}
    observed = 0
    for date, row in labels.iterrows():
        picks = {}
        for name in FACTORS:
            ranks = scores[name].loc[date].dropna()
            assert len(ranks) >= 16
            picks[name] = {"long": row.loc[ranks.nlargest(4, keep="first").index].to_numpy(),
                           "short": row.loc[ranks.nsmallest(4, keep="first").index].to_numpy()}
        if not all(np.isfinite(values).all() for sides in picks.values() for values in sides.values()):
            continue
        observed += 1
        for name, sides in picks.items():
            for side, values in sides.items():
                trades[name][side].extend(values)
    cost_output = {}
    for bps in (15, 8):
        cost = bps / 1e4
        stats = {}
        for name, sides in trades.items():
            stats[name] = {}
            for side, values in sides.items():
                raw = np.asarray(values)
                net = ((1 + raw) * (1 - cost) / (1 + cost) - 1 if side == "long"
                       else -raw - cost * (2 + raw))
                stats[name][side] = {
                    "count": len(net), "mean": float(net.mean()), "median": float(np.median(net)),
                    "up_5pct": float((net >= .05).mean()), "down_5pct": float((net <= -.05).mean()),
                } if len(net) else None
        cost_output[str(bps)] = stats
    return {"matched_clocks": observed, "missing_selected_label_clocks": len(labels) - observed,
            "by_cost_bp": cost_output}


def evaluate(metrics, results):
    required = metrics[CANDIDATE]
    full = required["full"]
    checks = {
        "native_statuses": all(r["status"] == "ok" for rows in metrics.values() for r in rows.values()),
        "sufficient_matched_clocks": all(results[year]["matched_clocks"] >= 40 for year in PLANS),
        "full_rank_ic": full["ic_mean"] > max(.03, *(metrics[n]["full"]["ic_mean"] for n in CONTROLS)),
        "full_ic_ir": full["ir"] > .5,
        "positive_ic_fraction": full["ic_positive_ratio"] > .55,
        "positive_each_year": all(required[year]["ic_mean"] > 0 for year in PLANS),
    }
    for cost, stats in results["full"]["by_cost_bp"].items():
        for side in ("long", "short"):
            row = stats[CANDIDATE][side]
            checks[f"{cost}bp_{side}_tail"] = row is not None and all(
                row["up_5pct"] > stats[name][side]["up_5pct"]
                and row["down_5pct"] <= stats[name][side]["down_5pct"]
                and row["mean"] > stats[name][side]["mean"] for name in CONTROLS
            )
    return checks


def main():
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    zoo = HERE / "zoo"
    sources = [HERE / "protocol.json", Path(__file__), SPOT, *PLANS.values(),
               HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
               AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
               AGENT / "src/tools/factor_analysis_tool.py", *sorted((zoo / "core").glob("*.py"))]
    spot = read(SPOT)
    plans = {year: read(p) for year, p in PLANS.items()}
    write(HERE / "freeze.json", {
        "sources": [receipt(p) for p in sources], "spot": spot["data_receipts"],
        "futures": {year: {key: plan[key] for key in ("data_receipts", "historical_schedule")}
                    for year, plan in plans.items()}, "economics_observed_at_freeze": False,
    })
    owner = Registry(zoo_root=zoo)
    assert set(owner.list()) == set(FACTORS) and not owner.health()["failed"], owner.health()
    cohorts, admission = {}, {}
    for year, plan in plans.items():
        features, labels, admission[year] = load_window(spot, plan)
        signals = {name: owner.compute(name, features) for name in FACTORS}
        common = signals[CANDIDATE].notna()
        assert all(frame.notna().equals(common) for frame in signals.values())
        cohorts[year] = (signals, labels)
        print(year, admission[year]["decisions"], "decision clocks", flush=True)
    cohorts["full"] = (
        {name: pd.concat([cohorts[year][0][name] for year in PLANS]).sort_index(axis=1)
         for name in FACTORS},
        pd.concat([cohorts[year][1] for year in PLANS]).sort_index(axis=1),
    )
    metrics = {name: {} for name in FACTORS}
    tail_results = {}
    for period, (scores, labels) in cohorts.items():
        return_path = output / f"{period}_labels.csv.gz"
        labels.to_csv(return_path, compression="gzip")
        for name, frame in scores.items():
            metrics[name][period] = native_review(output / name / period, frame, return_path)
        tail_results[period] = tails(scores, labels)
    gates = evaluate(metrics, tail_results)
    write(HERE / "result.json", {
        "native_outputs": metrics, "tails": tail_results, "input_admission": admission,
        "gates": gates, "advance": all(gates.values()), "native_factor_analysis_runs": 9,
        "causal_prefix_reproductions": len(PLANS), "funded_accounts": 0, "orders_enabled": False,
    })
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
