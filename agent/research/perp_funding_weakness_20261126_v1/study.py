"""Check whether funding and price weakness predict the same short opportunities."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from crypto_peer_spillover_20261126_v1.study import (
    AGENT, DAY, DELAY, PARENT, PRIMARY, SPLIT, Registry, checked, daily_panel, native_review,
    primary_labels, read, receipt, write,
)
from perp_discount_reversal_20261126_v1.study import summarize_tail


CONTROL = "core_btc_relative_weakness"
FUNDING = "core_perp_funding_pressure"
COMBINED = "core_funding_price_weakness"
FACTORS = (CONTROL, FUNDING, COMBINED)


def freeze(plan):
    paths = [
        HERE / "protocol.json", HERE / "short_scores.py", Path(__file__), PARENT,
        HERE.parent / "crypto_peer_spillover_20261126_v1/study.py",
        HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
        HERE.parent / "apex_volume_crypto_native_20261126_v1/okx_reported_leverage_attribution.json",
        AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
        AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py")),
    ]
    frozen = {"files": [receipt(path) for path in paths], "data": plan["data_receipts"],
              "pool": plan["historical_schedule"], "economics_observed_at_freeze": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == frozen
    else:
        write(anchor, frozen)


def funding_sums(frame, dates):
    one_hour = pd.Timedelta(hours=1)
    arrivals = pd.DatetimeIndex(frame.date) + one_hour
    assert str(arrivals.tz) == "UTC" and arrivals.is_monotonic_increasing and arrivals.is_unique
    rates = frame.funding_rate.to_numpy()
    assert np.isfinite(rates).all()
    left = arrivals.searchsorted(dates - DAY, side="right")
    right = arrivals.searchsorted(dates, side="right")
    limit = 9 * one_hour
    result = np.full(len(dates), np.nan)
    for i, (start, stop) in enumerate(zip(left, right, strict=True)):
        if start == 0 or start == stop:
            continue
        section = arrivals[start - 1:stop]
        if dates[i] - section[-1] > limit or dates[i] - DAY - section[0] > limit:
            continue
        if (section[1:] - section[:-1] > limit).any():
            continue
        result[i] = rates[start:stop].sum()
    return result


def observed_funding(plan, close, output):
    digests = read(checked(plan["data_receipts"]))
    evidence = {}
    totals = {}
    for pair in sorted(plan["pairs"]):
        stem = pair.replace("/", "_").replace(":", "_")
        key = f"futures/{stem}-1h-funding_rate.feather"
        evidence[pair] = {"path": str(Path(plan["datadir"]) / key), "sha256": digests[key]}
        rows = pd.read_feather(checked(evidence[pair]))
        totals[pair] = funding_sums(rows, close.index)
    write(output / "funding_input_receipts.json", evidence)
    return pd.DataFrame(totals, index=close.index).reindex(columns=close.columns)


def short_tails(scores, price_returns):
    signals = {name: scores[name].where(scores[name] > 0).where(price_returns.notna())
               for name in (CONTROL, COMBINED)}
    clocks = price_returns.index[(signals[CONTROL].count(axis=1) >= 8)
                                 & (signals[COMBINED].count(axis=1) >= 8)]
    rows = {"paired_dates": len(clocks)}
    for name, matrix in signals.items():
        selected = []
        for date in clocks:
            symbols = matrix.loc[date].nlargest(8, keep="first").index
            ratio = 1 + price_returns.loc[date, symbols].to_numpy()
            selected.extend(1 - ratio - .0015 * (1 + ratio))
        rows[name] = summarize_tail(selected)
    return rows


def main():
    plan = read(PARENT)
    freeze(plan)
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    daily, _ = daily_panel(plan, output)
    close = daily["close"].loc[PRIMARY - 9 * DAY:]
    funding = observed_funding(plan, close, output)
    features = {"close": close, "observed_funding_day": funding}
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"]
    raw = {name: registry.compute(name, features) for name in FACTORS}
    for cut in (SPLIT, pd.Timestamp("2026-09-01", tz="UTC")):
        prefix = {key: value.loc[:cut] for key, value in features.items()}
        for name in FACTORS:
            pd.testing.assert_frame_equal(registry.compute(name, prefix), raw[name].loc[:cut], check_exact=True)
    returns = primary_labels(plan, close.index, close.columns, output)
    allowed = daily["members"].loc[returns.index].eq(1) & raw[COMBINED].loc[returns.index].notna()
    allowed["BTC/USDT:USDT"] = False
    returns = returns.where(allowed)
    scores = {name: raw[name].loc[returns.index].where(allowed) for name in FACTORS}
    dates = returns.index
    cut = pd.Timestamp(plan["comparison_end"])
    windows = {
        "full": dates[dates + DAY + DELAY <= cut],
        "first": dates[dates + DAY + DELAY <= SPLIT],
        "second": dates[(dates >= SPLIT) & (dates + DAY + DELAY <= cut)],
    }
    predictive = {name: {} for name in FACTORS}
    for label, index in windows.items():
        csv = output / f"{label}_short_price_labels.csv.gz"
        (-returns.loc[index]).to_csv(csv, compression="gzip")
        for name in FACTORS:
            predictive[name][label] = native_review(output / name / label, scores[name].loc[index], csv)
        print("completed", label, flush=True)
    tail = short_tails(scores, returns)
    high, low = tail[COMBINED], tail[CONTROL]
    result = predictive[COMBINED]["full"]
    advance = bool(
        all(row["status"] == "ok" for row in predictive[COMBINED].values())
        and result["ic_mean"] > .03 and result["ir"] > .5 and result["ic_positive_ratio"] > .55
        and result["ic_count"] >= 40
        and all(predictive[COMBINED][period]["ic_mean"] > 0 for period in ("first", "second"))
        and all(result["ic_mean"] > predictive[name]["full"].get("ic_mean", 1) for name in (CONTROL, FUNDING))
        and tail["paired_dates"] >= 40 and high["up_5pct"] > low["up_5pct"]
        and high["down_5pct"] <= low["down_5pct"] and high["median"] >= low["median"]
    )
    write(HERE / "result.json", {"registry": registry.health(), "causal_prefix_replays": 6,
          "native_factor_analysis_calls": len(windows) * len(FACTORS), "predictive": predictive,
          "matched_short_tails": tail, "advance": advance, "funded_accounts": 0, "bench_records": 0,
          "orders_enabled": False})
    print({name: {key: row.get("ic_mean") for key, row in item.items()} for name, item in predictive.items()})
    print("advance", advance, tail)


if __name__ == "__main__":
    main()
