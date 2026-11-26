"""Screen weekly liquidity-volatility premia on the archived Binance futures universe."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_momentum_liquidity_20261126_v1.study import daily_archives, quote_history
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DAY, DELAY, IndependentShardRead, SIDES, WEEK, evaluate, funding_cash, positive_series,
)
from perp_discount_reversal_20261126_v1.study import AGENT, FT, Registry, checked, read, receipt, write


LOOKBACK = 28
CANDIDATE = "core_crypto_price_impact_variation"
CONTROLS = ("core_crypto_price_impact_mean_control", "core_crypto_impact_sample_price_volatility")
MODELS = (CANDIDATE, *CONTROLS)
FEATURES = ("close", "impact_mean", "impact_std", "price_std")
YEARS = ("2025", "2026")
GATE = FT / "research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_native_preflight.json"


def features(quotes, dates):
    grid = pd.date_range(dates[0] - LOOKBACK * DAY, dates[-1], freq="D")
    history = quotes.reindex(grid)
    returns = history.close.pct_change(fill_method=None)
    impact = returns.abs().div(history.quote)
    level = impact.rolling(LOOKBACK).mean()
    result = pd.DataFrame({
        "close": history.close,
        "impact_mean": level.where(level > 0),
        "impact_std": impact.rolling(LOOKBACK).std(ddof=0),
        "price_std": returns.rolling(LOOKBACK).std(ddof=0),
    }).reindex(dates)
    return result.where(result.notna().all(axis=1), axis=0)


def prepare(reference):
    manifest = read(checked(reference))
    schedule = read(checked(manifest["schedule"]))["days"]
    _, turnover_sources = daily_archives(manifest)
    start = pd.Timestamp(manifest["first_time"])
    stop = pd.Timestamp(manifest["stop_exclusive"])
    dates = pd.date_range(start, stop - WEEK - DELAY, freq="7D").as_unit("ns")
    membership = []
    for date in dates:
        day = schedule[date.strftime("%Y-%m-%d")]
        if len(set(day["pairs"])) != 80 or pd.Timestamp(day["latest_input_close"]) >= date:
            raise ValueError(f"Wrong pool size or liquidity clock at {date}")
        membership.append(dict.fromkeys(day["pairs"], True))
    active = pd.DataFrame(membership, index=dates).sort_index(axis=1).eq(True)
    reader = IndependentShardRead(reference)
    columns = {name: {} for name in FEATURES}
    targets = {"gross": {}, "funding": {}}
    turnover_checks = funding_checks = price_checks = 0
    middle = dates[len(dates) // 2]
    for index, pair in enumerate(active.columns, 1):
        quotes = quote_history(pair, turnover_sources)
        pooled = dates[active[pair]]
        expected_turnover = [schedule[date.strftime("%Y-%m-%d")]["ranked_quote_volume"][pair]
                             for date in pooled]
        np.testing.assert_allclose(quotes.quote.reindex(pooled), expected_turnover, rtol=1e-14, atol=0)
        turnover_checks += len(pooled)
        raw = features(quotes, dates)
        pd.testing.assert_frame_equal(raw.loc[:middle],
                                      features(quotes.loc[:middle], dates[dates <= middle]),
                                      check_exact=True)
        matched = pooled[raw.loc[pooled, "close"].notna()]
        native = positive_series(reader(pair, "1d-futures"), "close", positive_volume=True)
        np.testing.assert_allclose(native.shift(freq=DAY).reindex(matched),
                                   raw.loc[matched, "close"], rtol=1e-14, atol=0)
        price_checks += len(matched)
        for name in FEATURES:
            columns[name][pair] = raw.loc[matched, name]
        if len(matched):
            traded = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
            opened = traded.reindex(matched + DELAY).set_axis(matched)
            closed = traded.reindex(matched + WEEK + DELAY).set_axis(matched)
            mark = positive_series(reader(pair, "1h-mark"), "open")
            rates, verified = funding_cash(reader(pair, "1h-funding_rate"), mark, matched)
            targets["gross"][pair] = closed.div(opened).sub(1)
            targets["funding"][pair] = rates.div(opened)
            funding_checks += verified
        if index % 25 == 0 or index == len(active.columns):
            print(f"Verified inputs for {index}/{len(active.columns)} contracts", flush=True)
    panel = {name: pd.DataFrame(values, index=dates) for name, values in columns.items()}
    ready = panel["close"].count(axis=1).ge(40)
    labels = {name: pd.DataFrame(values, index=dates).reindex(columns=active.columns).loc[ready]
              for name, values in targets.items()}
    return {name: values.loc[ready] for name, values in panel.items()}, labels, {
        "scheduled_weeks": len(dates), "weeks_with_common_features": int(ready.sum()),
        "causal_prefix_checks": len(active.columns), "venue_turnover_checks": turnover_checks,
        "native_close_checks": price_checks, "funding_cash_checks": funding_checks,
        "shard_reader_calls": dict(reader.calls),
    }


def admission(results):
    pooled = results["pooled"]["native"]["with_funding"]
    checks = {
        "qualified_pooled_ic": pooled[CANDIDATE]["ic_mean"] > max(
            .03, *(pooled[name]["ic_mean"] for name in CONTROLS)
        ),
        "positive_both_years": all(
            results[year]["native"]["with_funding"][CANDIDATE]["ic_mean"] > 0 for year in YEARS
        ),
        "enough_matched_weeks": all(
            len(results[year]["matched_economic_dates"]) >= 30 for year in YEARS
        ),
    }
    decisions = {}
    for side in SIDES:
        flags = {}
        for cost in map(str, COSTS):
            overall = results["pooled"]["by_cost_bp"][cost]
            candidate = overall[CANDIDATE][side]
            flags[f"tail_at_{cost}bp"] = all(
                candidate["up_5pct"] > overall[control][side]["up_5pct"]
                and candidate["down_5pct"] <= overall[control][side]["down_5pct"]
                for control in CONTROLS
            )
            for year in YEARS:
                values = results[year]["by_cost_bp"][cost]
                flags[f"{year}_mean_at_{cost}bp"] = values[CANDIDATE][side]["mean"] > max(
                    0, *(values[control][side]["mean"] for control in CONTROLS)
                )
        decisions[side] = {"advance": all(checks.values()) and all(flags.values()), "checks": flags}
    return {"shared_checks": checks, "sides": decisions}


def main():
    registered = receipt(GATE)
    corpus = read(checked(registered))
    if not corpus["strategy_inputs_bound_to_native_engine"]:
        raise ValueError("The two-year market inputs do not have native receipts")
    contained = [
        Path(__file__), HERE / "protocol.json",
        *sorted((HERE / "zoo/core").glob("*.py")),
        *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                    "src/skills/factor-research/SKILL.md",
                                    "src/tools/factor_analysis_tool.py")),
        *(HERE.parent / name / "study.py" for name in (
            "crypto_momentum_liquidity_20261126_v1", "crypto_weekly_high_anchor_20261126_v1",
            "perp_discount_reversal_20261126_v1", "crypto_signed_semivariance_20261126_v1",
        )),
    ]
    frozen = {
        "sources": [receipt(path) for path in contained],
        "native_input_gate": registered, "market_manifest": corpus["manifest"],
        "local_economic_outcomes_observed_at_freeze": False, "orders_enabled": False,
    }
    path = HERE / "freeze.json"
    if path.exists():
        if read(path) != frozen:
            raise ValueError("A frozen liquidity-volatility input changed")
    else:
        write(path, frozen)
    panel, labels, evidence = prepare(corpus["manifest"])
    registry = Registry(zoo_root=HERE / "zoo")
    if set(registry.list()) != set(MODELS) or registry.health()["failed"]:
        raise ValueError("Not all three native registry factors loaded")
    scores = {name: registry.compute(name, panel) for name in MODELS}
    if not all(score.notna().equals(panel["close"].notna()) for score in scores.values()):
        raise ValueError("Candidate and controls lost common feature coverage")
    root = HERE / "diagnostics"
    root.mkdir()
    dates = panel["close"].index
    periods = {year: dates[dates.year == int(year)] for year in YEARS} | {"pooled": dates}
    results = {
        period: evaluate(root / period, {name: frame.loc[keep] for name, frame in scores.items()},
                         {name: frame.loc[keep] for name, frame in labels.items()})
        for period, keep in periods.items()
    }
    decision = admission(results)
    write(HERE / "result.json", {
        "freeze": receipt(path), "coverage": evidence, "periods": results, "admission": decision,
        "native_factor_analysis_runs": 2 * len(MODELS) * len(periods),
        "funded_accounts": 0, "orders_enabled": False,
    })
    print(decision, flush=True)


if __name__ == "__main__":
    main()
