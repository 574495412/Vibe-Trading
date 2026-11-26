"""Explain the fixed, completed dual-sort result using matched market benchmarks."""

from pathlib import Path
from statistics import fmean

import numpy as np
import pandas as pd

from study import (
    COSTS, DELAY, GATE, HERE, HOLD, IndependentShardRead, WEEK, YEARS, checked,
    funding_cash, positive_series, read, receipt, write,
)


BTC = "BTC/USDT:USDT"
SOURCE_ROLES = ("liquid_winner", "winner_control", "illiquid_loser", "loser_control")
ROLES = (*SOURCE_ROLES, "eligible_pool_equal_weight", "btc")


def net(price, funding, bp):
    fee = bp / 10000
    # The same initial notional and entry fee denominator is used for every leg.
    return ((1 + price) * (1 - fee) - funding) / (1 + fee) - 1


def read_btc(source, index):
    reader = IndependentShardRead(source)
    trades = positive_series(reader(BTC, "5m-futures"), "open", positive_volume=True)
    entry = trades.reindex(index + DELAY).set_axis(index)
    exit_ = trades.reindex(index + DELAY + HOLD).set_axis(index)
    rates = reader(BTC, "1h-funding_rate")
    mark = positive_series(reader(BTC, "1h-mark"), "open")
    first, a = funding_cash(rates, mark, index)
    second, b = funding_cash(rates, mark, index + WEEK)
    assert a == b == len(index)
    return exit_.div(entry).sub(1), (first + second.set_axis(index)).div(entry)


def summarize(per_date):
    data = pd.DataFrame(per_date).T
    delta = data.liquid_winner - data.btc
    wider_pool = data.eligible_pool_equal_weight
    selection = data.liquid_winner - wider_pool
    background = wider_pool - data.btc
    np.testing.assert_allclose(delta, selection + background, atol=1e-14, rtol=0)
    up, down = data.btc.ge(0), data.btc.lt(0)
    return {
        "matched_clocks": len(data), "mean_returns": data.mean().to_dict(),
        "liquid_winner_vs_price_winner_mean": float((data.liquid_winner - data.winner_control).mean()),
        "liquid_winner_vs_equal_weight_market_mean": float(selection.mean()),
        "equal_weight_market_vs_btc_mean": float(background.mean()),
        "liquid_winner_vs_btc_mean": float(delta.mean()),
        "liquid_winner_excess_vs_btc_positive_count": int(delta.gt(0).sum()),
        "liquid_winner_excess_vs_price_winner_positive_count": int(data.liquid_winner.gt(data.winner_control).sum()),
        "actual_btc_sign_description": {
            label: {"n": int(mask.sum()), "mean_returns": data.loc[mask].mean().to_dict()}
            for label, mask in (("nonnegative", up), ("negative", down)) if mask.any()
        },
    }


def main():
    output = HERE / "market_diagnostic.json"
    assert not output.exists()
    parent = receipt(HERE / "result.json")
    verification = read(HERE / "verification.json")
    assert parent["sha256"] == verification["result_sha256"]
    parent_result = read(checked(parent))
    freeze = read(checked(parent_result["freeze"]))
    manifest = freeze["manifest"]
    assert manifest == read(checked(freeze["source_gate"]))["manifest"] == read(GATE)["manifest"]
    sources = {"parent": parent, "market": manifest, "evaluation_implementation": receipt(Path(__file__))}
    root = HERE / "diagnostics/pooled"
    for key, name in (("fill", "gross/labels.csv.gz"), ("funding", "funding.csv.gz"),
                      ("matches", "matching_selections.json")):
        row = receipt(root / name)
        assert row["sha256"] == verification["audit_input_sha256"]["pooled"][key]
        sources[key] = row
    fills, funding = (pd.read_csv(checked(sources[name]), index_col=0, parse_dates=True)
                      for name in ("fill", "funding"))
    chosen = read(checked(sources["matches"]))
    clocks = pd.DatetimeIndex(list(chosen)).as_unit("ns")
    assert list(chosen) == parent_result["outcomes"]["pooled"]["matched_clocks"]
    gross_btc, cash_btc = read_btc(manifest, clocks)
    pool_size, columns, summaries = {}, {}, {}
    for bp in COSTS:
        levels = net(fills.loc[clocks], funding.loc[clocks], bp)
        comparison = net(gross_btc, cash_btc, bp)
        assert np.isfinite(comparison).all()
        per_date = {}
        for clock, row in levels.iterrows():
            date = clock.isoformat()
            usable = row.dropna()
            pool_size[date] = len(usable)
            combined = {name: fmean(usable.loc[chosen[date][name]]) for name in SOURCE_ROLES}
            combined.update(eligible_pool_equal_weight=fmean(usable), btc=float(comparison.at[clock]))
            per_date[date] = {name: combined[name] for name in ROLES}
        reports = {}
        for period in (*YEARS, "pooled"):
            slice_ = {date: row for date, row in per_date.items() if period == "pooled" or date[:4] == period}
            reports[period] = summarize(slice_)
            original = parent_result["outcomes"][period]["by_cost_bp"][str(bp)]
            for name in SOURCE_ROLES:
                assert np.isclose(reports[period]["mean_returns"][name], original[name]["equal_clock_mean"],
                                  atol=1e-13, rtol=0)
        columns[str(bp)], summaries[str(bp)] = per_date, reports
    write(output, {
        "role": "Retrospective attribution of fixed signals using broad market and BTC offset controls",
        "funded_accounts": 0, "orders_enabled": False, "source_study_gate_reused": False,
        "sources": sources, "same_utc_candidate_decisions": len(clocks),
        "usable_pool_assets_by_clock": pool_size, "summary_by_cost_bp": summaries, "labels_by_cost_bp": columns,
    })
    for year in (*YEARS, "pooled"):
        print(year, {name: round(value * 100, 4) for name, value in summaries["15"][year]["mean_returns"].items()})


if __name__ == "__main__":
    main()
