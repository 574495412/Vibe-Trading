"""Study tradable-perpetual downside beta and the separate stress-short rule."""

from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_weekly_high_anchor_20261126_v1.study import (
    COSTS, DELAY, GATE, IndependentShardRead, TAIL_SIZE, WEEK, YEARS,
    evaluate, funding_cash, positive_series,
)
from perp_discount_reversal_20261126_v1.study import (
    AGENT, Registry, checked, read, receipt, summarize_tail, write,
)


BTC = "BTC/USDT:USDT"
LOOKBACK = 26
FLOOR = 6
DOWN = "core_perp_downside_beta"
UP = "core_perp_upside_beta"
ORDINARY = "core_perp_ordinary_beta"
MODELS = (DOWN, ORDINARY, UP)
FEATURES = ("downside_beta", "ordinary_beta", "upside_beta")


def estimates(market, asset):
    """Read the slopes from the two sign-specific columns of one regression."""
    mask = market <= 0
    base = np.column_stack((np.ones(len(market)), market))
    split = np.column_stack((base[:, 0], np.where(mask, market, 0.0), np.where(mask, 0.0, market)))
    piece, _, rank, _ = np.linalg.lstsq(split, asset, rcond=None)
    ordinary = np.linalg.lstsq(base, asset, rcond=None)[0][1]
    assert rank == 3
    # The paper prints a market-by-down indicator. Read its actual sign slopes
    # instead of relying on the switched coefficient labels in the discussion.
    written = np.column_stack((base, market * mask))
    represented = np.linalg.lstsq(written, asset, rcond=None)[0]
    np.testing.assert_allclose(piece[1], represented[1] + represented[2], rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(piece[2], represented[1], rtol=1e-10, atol=1e-10)
    return np.stack([piece[1], ordinary, piece[2]])


def exposures(closes, decisions, members):
    market = closes[BTC].pct_change(fill_method=None)
    assets = closes.drop(columns=BTC).pct_change(fill_method=None)
    panels = {field: pd.DataFrame(np.nan, index=decisions, columns=assets.columns) for field in FEATURES}
    source_checks = 0
    for date in decisions:
        sample = pd.date_range(date - (LOOKBACK - 1) * WEEK, date, freq="7D")
        x = market.loc[sample].to_numpy()
        assert np.isfinite(x).all()
        if min(sum(x > 0), sum(x <= 0)) < FLOOR:
            continue
        returns = assets.loc[sample]
        valid = returns.notna().all(axis=0) & members.loc[date]
        if not valid.any():
            continue
        pieces = estimates(x, returns.loc[:, valid].to_numpy())
        for field, values in zip(FEATURES, pieces, strict=True):
            panels[field].loc[date, valid] = values
        source_checks += int(valid.sum())
    panels["close"] = closes.loc[decisions, assets.columns].where(panels[FEATURES[0]].notna())
    return panels, market.loc[decisions], source_checks


def quote_labels(reader, pair, clocks):
    entry_time = clocks + DELAY
    tape = positive_series(reader(pair, "5m-futures"), "open", positive_volume=True)
    entry = tape.reindex(entry_time).set_axis(clocks)
    end = tape.reindex(entry_time + WEEK).set_axis(clocks)
    marks = positive_series(reader(pair, "1h-mark"), "open")
    funding, cash_checks = funding_cash(reader(pair, "1h-funding_rate"), marks, clocks)
    return end.div(entry).sub(1), funding.div(entry), cash_checks


def prepare(manifest):
    source = read(checked(manifest))
    provider = IndependentShardRead(manifest)
    schedule = read(checked(source["schedule"]))
    start, stop = map(pd.Timestamp, (source["first_time"], source["stop_exclusive"]))
    dates = pd.date_range(start, stop - WEEK - DELAY, freq="7D").as_unit("ns")
    warmup = pd.date_range(start - LOOKBACK * WEEK, dates[-1], freq="7D").as_unit("ns")
    rows = []
    for clock in dates:
        entry = schedule["days"][clock.date().isoformat()]
        assert pd.Timestamp(entry["latest_input_close"]) < clock
        assert len(entry["pairs"]) == len(set(entry["pairs"])) == 80
        rows.append(dict.fromkeys(entry["pairs"], True))
    membership = pd.DataFrame(rows, index=dates).sort_index(axis=1).eq(True).drop(columns=BTC)
    daily = {pair: positive_series(provider(pair, "1d-futures"), "close", positive_volume=True)
             for pair in (*membership.columns, BTC)}
    closes = pd.DataFrame({pair: series.shift(freq="D").reindex(warmup) for pair, series in daily.items()})
    data, market, checks = exposures(closes, dates, membership)
    stop_prefix = dates[len(dates) // 2]
    prefix, market_prefix, _ = exposures(closes.loc[:stop_prefix], dates[dates <= stop_prefix], membership.loc[:stop_prefix])
    for field, expected in prefix.items():
        pd.testing.assert_frame_equal(expected, data[field].loc[:stop_prefix], check_exact=True)
    pd.testing.assert_series_equal(market.loc[:stop_prefix], market_prefix, check_exact=True)
    clocks = dates[data["close"].count(axis=1).ge(40)]
    data = {field: panel.loc[clocks] for field, panel in data.items()}
    gross, funding, settlements = {}, {}, 0
    for pair in (*membership.columns, BTC):
        picked = clocks if pair == BTC else clocks[data["close"][pair].notna()]
        if not len(picked):
            continue
        gross[pair], funding[pair], count = quote_labels(provider, pair, picked)
        settlements += count
    liabilities = {key: pd.DataFrame(cols, index=clocks)
                   for key, cols in (("gross", gross), ("funding", funding))}
    labels = {key: values.reindex(columns=membership.columns) for key, values in liabilities.items()}
    btc_quotes = {key: frame[BTC] for key, frame in liabilities.items()}
    return data, labels, market.loc[clocks], btc_quotes, {
        "source_equation_equivalent_estimates": checks, "funding_cash_window_recomputations": settlements,
        "causal_prefix_checks": len(prefix) + 1, "decision_clocks": len(clocks),
        "independent_source_reads": dict(provider.calls),
    }


def stress_short(scores, targets, market, btc):
    named = (DOWN, ORDINARY, "BTC")
    realized = {name: [] for name in named}
    clocks = []
    for clock in market.index[market.lt(0)]:
        chosen = {}
        for name in (DOWN, ORDINARY):
            selected = scores[name].loc[clock].nlargest(TAIL_SIZE).index
            chosen[name] = np.column_stack((targets["gross"].loc[clock, selected],
                                            targets["funding"].loc[clock, selected]))
        chosen["BTC"] = np.array([[btc["gross"].at[clock], btc["funding"].at[clock]]])
        if not all(len(points) == (1 if name == "BTC" else TAIL_SIZE) and np.isfinite(points).all()
                   for name, points in chosen.items()):
            continue
        clocks.append(clock.isoformat())
        for name, points in chosen.items():
            realized[name].extend(points)
    result = {}
    for cost in COSTS:
        fee = cost / 10000
        case = {}
        for name, samples in realized.items():
            price, cash = np.asarray(samples).T
            net = (-price + cash - fee * (2 + price)) / (1 + fee)
            case[name] = {**summarize_tail(net.tolist()), "mean": float(net.mean())}
        result[str(cost)] = case
    return {"matched_clocks": clocks, "by_cost_bp": result}


def decide(premium, hedge):
    pooled = premium["pooled"]
    native = pooled["native"]["with_funding"]
    shared = (
        native[DOWN]["ic_mean"] > max(.03, native[ORDINARY]["ic_mean"], native[UP]["ic_mean"])
        and all(premium[y]["native"]["with_funding"][DOWN]["ic_mean"] > 0
                and len(premium[y]["matched_economic_dates"]) >= 30 for y in YEARS)
    )
    payoffs, hedging = {}, {}
    for fee in map(str, COSTS):
        outcomes = pooled["by_cost_bp"][fee]
        for side in ("long", "short"):
            p = outcomes[DOWN][side]
            payoffs[f"{side}_{fee}bp"] = {
                "all_years_positive_and_superior": all(
                    (case := premium[y]["by_cost_bp"][fee])[DOWN][side]["mean"] >
                    max(0, case[ORDINARY][side]["mean"], case[UP][side]["mean"]) for y in YEARS),
                "better_tails": all(p["up_5pct"] > outcomes[n][side]["up_5pct"]
                                    and p["down_5pct"] <= outcomes[n][side]["down_5pct"] for n in (ORDINARY, UP)),
            }
        h = hedge["pooled"]["by_cost_bp"][fee]
        hedging[fee] = {
            "all_years_positive_and_superior": all(
                len(hedge[y]["matched_clocks"]) >= 12 and (case := hedge[y]["by_cost_bp"][fee])[DOWN]["mean"] >
                max(0, case[ORDINARY]["mean"], case["BTC"]["mean"]) for y in YEARS),
            "better_tails": all(h[DOWN]["up_5pct"] > h[n]["up_5pct"]
                                and h[DOWN]["down_5pct"] <= h[n]["down_5pct"] for n in (ORDINARY, "BTC")),
        }
    return {
        "risk_premium_predictive_gate": shared, "risk_premium_payoffs": payoffs, "stress_short_checks": hedging,
        "risk_premium_advance": shared and any(all(all(payoffs[f"{side}_{fee}bp"].values()) for fee in COSTS)
                                               for side in ("long", "short")),
        "stress_short_advance": all(all(flags.values()) for flags in hedging.values()),
    }


def main():
    source_gate = receipt(GATE)
    data = read(checked(source_gate))
    market = data["manifest"]
    assert data["checked_full_native_runner_and_sources"]
    files = [Path(__file__), HERE / "protocol.json", HERE / "source.pdf", HERE / "source_review.json",
             HERE.parent / "crypto_weekly_high_anchor_20261126_v1/study.py",
             HERE.parent / "crypto_signed_semivariance_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py", AGENT.parent / "pyproject.toml",
             *(AGENT / name for name in ("src/factors/registry.py", "src/factors/factor_analysis_core.py",
                                         "src/tools/factor_analysis_tool.py", "src/tools/doc_reader_tool.py",
                                         "src/skills/factor-research/SKILL.md", "src/skills/strategy-dev-manager/SKILL.md")),
             *sorted((HERE / "zoo/core").glob("*.py"))]
    freeze = HERE / "freeze.json"
    protocol = {"files": [receipt(path) for path in files], "native_input_gate": source_gate, "market_manifest": market,
                "git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
                "economics_observed_at_freeze": False}
    if freeze.exists():
        assert read(freeze) == protocol
    else:
        write(freeze, protocol)
    panel, targets, market_return, btc, coverage = prepare(market)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(MODELS) and not registry.health()["failed"]
    scores = {model: registry.compute(model, panel) for model in MODELS}
    assert all(f.notna().equals(panel["close"].notna()) for f in scores.values())
    run = HERE / "diagnostics"
    run.mkdir(exist_ok=False)
    p_case, h_case = {}, {}
    for year in (*YEARS, "pooled"):
        dates = market_return.index if year == "pooled" else market_return.index[market_return.index.year == int(year)]
        scores_part = {n: f.loc[dates] for n, f in scores.items()}
        returns = {n: f.loc[dates] for n, f in targets.items()}
        p_case[year] = evaluate(run / year, scores_part, returns)
        h_case[year] = stress_short(scores_part, returns, market_return.loc[dates],
                                    {n: f.loc[dates] for n, f in btc.items()})
        context = pd.DataFrame({"last_completed_btc_return": market_return.loc[dates],
                                "btc_gross_hold": btc["gross"].loc[dates], "btc_funding_hold": btc["funding"].loc[dates]})
        context.to_csv(run / year / "btc_observed_context.csv")
        print(year, len(p_case[year]["matched_economic_dates"]), len(h_case[year]["matched_clocks"]), flush=True)
    outcome = decide(p_case, h_case)
    write(HERE / "result.json", {"freeze": receipt(freeze), "coverage": coverage, "downside_risk_premium": p_case,
                                 "stress_short": h_case, "decision": outcome, "native_factor_analysis_runs": 24,
                                 "funded_accounts": 0, "orders_enabled": False})
    print(outcome, flush=True)


if __name__ == "__main__":
    main()
