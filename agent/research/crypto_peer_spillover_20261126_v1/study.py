"""Screen a fixed crypto peer-spillover factor on the native Vibe-Trading tools."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from perp_discount_reversal_20261126_v1.study import (
    AGENT, CANDIDATE as TAIL_CANDIDATE, DELAY, FT, PARENT,
    REFERENCE as TAIL_CONTROL, Registry, checked, native_review,
    price_input, read, receipt, tail_diagnostics, write,
)


FIRST = pd.Timestamp("2025-01-01T00:00:00Z")
PRIMARY = pd.Timestamp("2026-01-01T00:00:00Z")
SPLIT = pd.Timestamp("2026-07-01T00:00:00Z")
DAY = pd.Timedelta(days=1)
CONTROL = "core_crypto_residual_own"
PEER = "core_crypto_peer_spillover"
BLEND = "core_crypto_peer_blend"
FACTORS = (CONTROL, PEER, BLEND)
RANKING_2025 = FT / "research/crypto/nfi80_extended_windows_20261126_v1/2025_availability.json"


def freeze(plan):
    sources = [HERE / "protocol.json", HERE / "peer_scores.py", Path(__file__), PARENT,
               HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
               AGENT / "src/factors/factor_analysis_core.py", AGENT / "src/factors/registry.py",
               AGENT / "src/tools/factor_analysis_tool.py",
               FT / "research/crypto/nfi80_online_baseline_20261125_v1/holdout_schedule.py",
               FT / "research/crypto/nfi80_extended_windows_20261126_v1/year_coverage.py",
               RANKING_2025,
               FT / "deploy/nfi80_selected/light_selector.py",
               *sorted((HERE / "zoo/core").glob("*.py"))]
    value = {"sources": [receipt(path) for path in sources], "data": plan["data_receipts"],
             "schedule": plan["historical_schedule"], "economics_observed_at_freeze": False}
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert read(anchor) == value
    else:
        write(anchor, value)


def daily_panel(plan, output):
    parent = read(checked(plan["historical_schedule"]))
    prior = read(RANKING_2025)
    history = read(checked(prior["schedule"]))
    assert prior["target_days"] == prior["rankable_days"] == len(history["days"]) == 365
    assert history["daily_sources"] == parent["daily_sources"]
    bound = pd.Timestamp(plan["comparison_end"])
    grid = pd.date_range(FIRST - 61 * DAY, bound.normalize(), freq="D")
    pairs = sorted(parent["daily_sources"])
    decisions = grid[grid >= FIRST]
    closes, opens = {}, {}
    for pair in pairs:
        rows = read(checked(parent["daily_sources"][pair]))
        dates = pd.to_datetime([int(row[0]) for row in rows], utc=True, unit="ms")
        ends = pd.to_datetime([int(row[6]) for row in rows], utc=True, unit="ms")
        assert dates.is_unique and dates.is_monotonic_increasing and (ends < dates + DAY).all()
        usable = np.array([float(row[5]) > 0 for row in rows])
        close = pd.Series([float(row[4]) for row in rows], index=dates + DAY).where(usable)
        open_ = pd.Series([float(row[1]) for row in rows], index=dates).where(usable)
        closes[pair] = close.loc[close.index <= bound].reindex(grid)
        opens[pair] = open_.loc[open_.index <= bound].reindex(grid)
    schedules = {**history["days"], **parent["days"]}
    assert len(schedules) == len(decisions)
    assert all(pd.Timestamp(row["latest_input_close"]) < pd.Timestamp(day, tz="UTC")
               for day, row in schedules.items())
    membership = pd.DataFrame(
        [dict.fromkeys(schedules[date.date().isoformat()]["pairs"], 1) for date in decisions],
        index=decisions,
    ).reindex(index=grid, columns=pairs).fillna(0)
    assert membership.loc[decisions].sum(axis=1).eq(80).all()
    close_frame = pd.DataFrame(closes, index=grid)
    open_frame = pd.DataFrame(opens, index=grid)
    assert (close_frame > 0).equals(close_frame.notna()) and (open_frame > 0).equals(open_frame.notna())
    write(output / "daily_admission.json", {
        "sources": parent["daily_sources"], "days": len(schedules),
        "prior_rank_schedule": prior["schedule"], "existing_decisions_reused": len(parent["days"]),
        "pairs": len(pairs),
    })
    return {"close": close_frame, "members": membership}, open_frame


def primary_labels(plan, index, columns, output):
    admitted = read(checked(plan["data_receipts"]))
    cutoff = pd.Timestamp(plan["comparison_end"])
    clocks = index[index >= PRIMARY]
    out = pd.DataFrame(np.nan, index=clocks, columns=columns)
    sources = {}
    for pair in sorted(plan["pairs"]):
        stem = pair.replace("/", "_").replace(":", "_")
        key = f"futures/{stem}-5m-futures.feather"
        sources[pair] = {"path": str(Path(plan["datadir"]) / key), "sha256": admitted[key]}
        data = price_input(checked(sources[pair]), ["open", "volume"])
        quote = data.open.where(data.volume > 0)
        first, last = clocks + DELAY, clocks + DELAY + DAY
        enter, exit_ = quote.reindex(first).to_numpy(), quote.reindex(last).to_numpy()
        values = np.full(len(clocks), np.nan)
        observed = (enter > 0) & (exit_ > 0) & (last <= cutoff)
        values[observed] = exit_[observed] / enter[observed] - 1
        out[pair] = values
    write(output / "primary_inputs.json", sources)
    return out


def causality(registry, panel, raw):
    for date in (PRIMARY, SPLIT):
        prefix = {key: value.loc[:date] for key, value in panel.items()}
        for name in FACTORS:
            pd.testing.assert_frame_equal(
                registry.compute(name, prefix), raw[name].loc[:date], rtol=1e-12, atol=1e-12,
            )
    assert raw[CONTROL].notna().equals(raw[PEER].notna())
    assert raw[PEER].notna().equals(raw[BLEND].notna())
    assert not raw[PEER]["BTC/USDT:USDT"].notna().any()
    return {"prefix_replays": 6, "exact_common_support": True, "btc_excluded_from_peer_ranks": True}


def windows(primary, delayed):
    return {
        "primary_full": primary,
        "primary_h1": primary.loc[primary.index + DAY + DELAY <= SPLIT],
        "primary_h2": primary.loc[primary.index >= SPLIT],
        "delayed_2025": delayed.loc[(delayed.index >= FIRST) & (delayed.index + 2 * DAY < PRIMARY)],
        "delayed_2026": delayed.loc[delayed.index >= PRIMARY],
    }


def evaluate(predictive, scores, labels, factor):
    keys = ("primary_full", "primary_h1", "primary_h2")
    full, h1, h2 = (predictive[factor][key] for key in keys)
    tail = tail_diagnostics({TAIL_CANDIDATE: scores[factor].loc[labels.index],
                             TAIL_CONTROL: scores[CONTROL].loc[labels.index]}, labels)
    c, b = tail.pop(TAIL_CANDIDATE), tail.pop(TAIL_CONTROL)
    tail.update({"candidate": c, "own_residual_control": b})
    passed = bool(
        all(row["status"] == "ok" for row in (full, h1, h2))
        and full["ic_mean"] > .03 and full["ir"] > .5 and full["ic_positive_ratio"] > .55
        and full["ic_count"] >= 40 and h1["ic_mean"] > 0 and h2["ic_mean"] > 0
        and full["ic_mean"] > predictive[CONTROL]["primary_full"].get("ic_mean", 1)
        and tail["paired_dates"] >= 40 and c["up_5pct"] > b["up_5pct"]
        and c["down_5pct"] <= b["down_5pct"] and c["median"] >= b["median"]
    )
    return {"advance": passed, "primary_tail": tail}


def main():
    plan = read(PARENT)
    assert pd.Timestamp(plan["start"]) == PRIMARY
    freeze(plan)
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    panel, daily = daily_panel(plan, output)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"]
    scores = {name: registry.compute(name, panel) for name in FACTORS}
    validation = causality(registry, panel, scores)
    primary = primary_labels(plan, daily.index, daily.columns, output)
    delayed = daily.shift(-2) / daily.shift(-1) - 1
    cohort = windows(primary, delayed)
    predictive = {name: {} for name in FACTORS}
    for label, frame in cohort.items():
        usable = scores[CONTROL].loc[frame.index].notna()
        frame = frame.where(usable)
        quotes = output / f"{label}_returns.csv.gz"
        frame.to_csv(quotes, compression="gzip")
        for name in FACTORS:
            predictive[name][label] = native_review(output / name / label, scores[name].loc[frame.index], quotes)
        print("completed", label, flush=True)
    result = {name: evaluate(predictive, scores, primary, name) for name in (PEER, BLEND)}
    write(HERE / "result.json", {
        "registry": registry.health(), "native_factor_analysis_calls": len(cohort) * len(FACTORS),
        "checks": validation, "predictive": predictive, "decisions": result,
        "account_run_count": 0, "bench_run_count": 0, "orders_enabled": False,
    })
    print({name: [item.get("ic_mean") for item in rows.values()] for name, rows in predictive.items()})
    print(result)


if __name__ == "__main__":
    main()
