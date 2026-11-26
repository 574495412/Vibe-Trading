"""Evaluate crypto comomentum through the Vibe factor registry and factor_analysis."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from crypto_direction_2024_20261126_v1.study import (
    DIRECTION, REVERSAL, SOURCE, daily_input, evaluate_tails,
)
from crypto_peer_spillover_20261126_v1.study import (
    AGENT, DAY, PARENT, RANKING_2025, Registry, checked, daily_panel,
    native_review, read, receipt, write,
)
from crypto_trend_efficiency_20261126_v1.study import merge_panels
from zoo.core.crypto_comomentum_20 import BTC, beta_residual, peer_correlation


CANDIDATE = "core_crypto_comomentum_20"
CONTROLS = ("core_crypto_comom_momentum", "core_crypto_comom_reversal")
FACTORS = (CANDIDATE, *CONTROLS)
YEARS = ("2024", "2025", "2026")


def verify_formulas(close):
    # Independent explicit correlation and least-squares implementations.
    rng = np.random.default_rng(0)
    sample = pd.DataFrame(rng.normal(size=(30, 8)))
    np.testing.assert_allclose(
        peer_correlation(sample), (sample.corr().sum() - 1) / 7, atol=1e-12,
    )
    returns = np.log(close.dropna(axis=1).iloc[:120]).diff()
    actual = beta_residual(returns).iloc[-1]
    x = np.column_stack([np.ones(60), returns[BTC].iloc[-61:-1].to_numpy()])
    coefficients = np.linalg.lstsq(x, returns.iloc[-61:-1], rcond=None)[0]
    expected = returns.iloc[-1] - np.array([1, returns[BTC].iloc[-1]]) @ coefficients
    np.testing.assert_allclose(actual, expected, atol=1e-12)
    return int(len(actual))


def confirm_causality(registry, panel, scores):
    for boundary in ("2024-07-01", "2025-07-01", "2026-07-01"):
        prefix = {key: frame.loc[:boundary] for key, frame in panel.items()}
        for name in FACTORS:
            pd.testing.assert_frame_equal(
                registry.compute(name, prefix), scores[name].loc[:boundary],
                rtol=1e-12, atol=1e-12,
            )
    candidate = scores[CANDIDATE]
    assert not candidate[BTC].notna().any()
    assert not (candidate.notna() & panel["members"].ne(1)).any(axis=None)
    assert candidate.abs().max().max() <= 1
    assert candidate.notna().sum(axis=1).le(40).all()


def evaluate(stats, tails):
    diagnostics = stats[CANDIDATE]
    full = diagnostics["full"]
    gates = {
        "analysis_ok": all(row["status"] == "ok" for measures in stats.values() for row in measures.values()),
        "full_ic_floor": full.get("ic_mean", 0) > .03,
        "full_ic_above_controls": all(full.get("ic_mean", 0) > stats[name]["full"].get("ic_mean", 1)
                                      for name in CONTROLS),
        "full_ir_floor": full.get("ir", 0) > .50,
        "full_ic_positive_share": full.get("ic_positive_ratio", 0) > .55,
        "positive_ic_every_year": all(diagnostics[year].get("ic_mean", 0) > 0 for year in YEARS),
    }
    for name in CONTROLS:
        comparison = tails["full"][name]
        enough = comparison["complete_dates"] >= 40
        gates[f"{name}_matched_dates"] = enough
        for side in ("long", "short"):
            a = comparison["sleeves"][CANDIDATE][side]
            b = comparison["sleeves"][name][side]
            gates[f"{name}_{side}_tail"] = enough and (
                a["up_5pct"] > b["up_5pct"] and a["down_5pct"] <= b["down_5pct"]
                and a["median"] >= b["median"]
            )
    return gates


def main():
    definition = HERE / "zoo"
    files = [HERE / "protocol.json", Path(__file__), SOURCE, PARENT, RANKING_2025,
             AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
             AGENT / "src/tools/factor_analysis_tool.py",
             HERE.parent / "crypto_direction_2024_20261126_v1/study.py",
             HERE.parent / "crypto_tail_decomposition_20261126_v1/study.py",
             HERE.parent / "crypto_trend_efficiency_20261126_v1/study.py",
             HERE.parent / "crypto_peer_spillover_20261126_v1/study.py",
             HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
             *sorted((definition / "core").glob("*.py"))]
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    parent = read(PARENT)
    write(HERE / "freeze.json", {
        "sources": [receipt(path) for path in files],
        "historical_schedule": parent["historical_schedule"],
        "economics_observed_at_freeze": False,
    })
    source = read(SOURCE)
    checked(source["source_builder"])
    older, old_open = daily_input(source)
    newer, new_open = daily_panel(parent, output)
    inputs = {name: merge_panels(older[name], newer[name]) for name in older}
    # The source universes can differ for contracts that listed in the later period.
    inputs["members"] = inputs["members"].fillna(0)
    opens = merge_panels(old_open, new_open)
    formulas_verified_on = verify_formulas(inputs["close"])
    registry = Registry(zoo_root=definition)
    assert set(registry.list()) == set(FACTORS) and not registry.health()["failed"], registry.health()
    scores = {name: registry.compute(name, inputs) for name in FACTORS}
    confirm_causality(registry, inputs, scores)
    labels = opens.shift(-6).div(opens.shift(-1)) - 1
    support = scores[CANDIDATE].notna() & labels.notna()
    scores = {name: values.where(support) for name, values in scores.items()}
    assert all(values.notna().equals(support) for values in scores.values())
    labels = labels.where(support)
    last = pd.Timestamp(parent["comparison_end"])
    cohorts = {}
    for year in YEARS:
        start = pd.Timestamp(f"{year}-01-01", tz="UTC")
        end = min(start + pd.offsets.YearBegin(), last)
        dates = pd.date_range(start, end.normalize(), freq="5D")
        dates = dates[dates + 6 * DAY < end]
        cohorts[year] = dates[support.loc[dates].sum(axis=1).ge(16)]
    cohorts["full"] = cohorts["2024"].append([cohorts["2025"], cohorts["2026"]])
    stats = {name: {} for name in FACTORS}
    tails = {}
    for period, dates in cohorts.items():
        labels_csv = output / f"{period}_labels.csv.gz"
        labels.loc[dates].to_csv(labels_csv, compression="gzip")
        for name in FACTORS:
            stats[name][period] = native_review(output / name / period, scores[name].loc[dates], labels_csv)
        tails[period] = {}
        for name in CONTROLS:
            pair = {DIRECTION: scores[CANDIDATE], REVERSAL: scores[name]}
            comparison = evaluate_tails(pair, labels.loc[dates])
            sleeves = comparison["sleeves"]
            comparison["sleeves"] = {CANDIDATE: sleeves[DIRECTION], name: sleeves[REVERSAL]}
            tails[period][name] = comparison
            assert tails[period][name]["complete_dates"] == len(dates)
        print("native comomentum analysis", period, len(dates), flush=True)
    gates = evaluate(stats, tails)
    write(HERE / "result.json", {
        "predictive": stats, "tails": tails, "gates": gates, "advance": all(gates.values()),
        "dates": {period: [date.isoformat() for date in dates] for period, dates in cohorts.items()},
        "native_factor_analysis_runs": len(FACTORS) * len(cohorts),
        "causal_prefix_reproductions": 3 * len(FACTORS),
        "independent_beta_checks": formulas_verified_on, "funded_accounts": 0,
        "registry": registry.health(), "orders_enabled": False,
    })
    print("advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
