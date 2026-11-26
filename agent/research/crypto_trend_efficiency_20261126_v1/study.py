"""Screen 20-day trend efficiency against plain momentum on 5-day labels."""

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
    AGENT, DAY, PARENT, RANKING_2025, Registry, checked, daily_panel, native_review, read, receipt, write,
)


EFFICIENCY = "core_crypto_signed_efficiency_20"
MOMENTUM = "core_crypto_directional_return_20"
NAMES = (EFFICIENCY, MOMENTUM)


def merge_panels(older, newer):
    boundary = pd.Timestamp("2025-01-01", tz="UTC")
    prior = older.loc[older.index < boundary]
    following = newer.loc[newer.index >= boundary]
    joined = pd.concat([prior, following]).sort_index(axis=1)
    assert joined.index.is_unique and np.all(joined.index[1:] - joined.index[:-1] == DAY)
    return joined


def causal_check(registry, inputs, calculated):
    for boundary in (pd.Timestamp("2024-07-01", tz="UTC"), pd.Timestamp("2025-07-01", tz="UTC")):
        prefix = {"close": inputs["close"].loc[:boundary]}
        for name in NAMES:
            pd.testing.assert_frame_equal(registry.compute(name, prefix), calculated[name].loc[:boundary],
                                          check_exact=True)
    assert (calculated[EFFICIENCY].fillna(0).abs() <= 1 + 1e-12).all(axis=None)


def main():
    files = [
        HERE / "protocol.json", Path(__file__), SOURCE, PARENT, RANKING_2025,
        HERE.parent / "crypto_direction_2024_20261126_v1/study.py",
        HERE.parent / "crypto_peer_spillover_20261126_v1/study.py",
        AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
        AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py")),
    ]
    output = HERE / "diagnostics"
    output.mkdir(exist_ok=False)
    write(HERE / "freeze.json", {"sources": [receipt(path) for path in files],
                                 "economics_observed_at_freeze": False})
    old, open_old = daily_input(read(SOURCE))
    parent = read(PARENT)
    new, open_new = daily_panel(parent, output)
    full = {key: merge_panels(old[key], new[key]) for key in old}
    opens = merge_panels(open_old, open_new)
    owner = Registry(zoo_root=HERE / "zoo")
    raw = {name: owner.compute(name, {"close": full["close"]}) for name in NAMES}
    assert set(owner.list()) == set(NAMES) and not owner.health()["failed"]
    causal_check(owner, full, raw)
    support = full["members"].eq(1) & raw[EFFICIENCY].notna() & raw[MOMENTUM].notna()
    scores = {name: values.where(support) for name, values in raw.items()}
    labels = opens.shift(-6) / opens.shift(-1) - 1
    final_clock = pd.Timestamp(parent["comparison_end"])
    cohorts = {}
    for year in (2024, 2025, 2026):
        start = pd.Timestamp(f"{year}-01-01", tz="UTC")
        finish = min(start + pd.offsets.YearBegin(), final_clock)
        grid = pd.date_range(start, finish.normalize(), freq="5D")
        cohorts[str(year)] = grid[grid + 6 * DAY < finish]
    cohorts["full"] = cohorts["2024"].append([cohorts["2025"], cohorts["2026"]])
    stats = {name: {} for name in NAMES}
    tails = {}
    for label, index in cohorts.items():
        csv = output / f"{label}_labels.csv.gz"
        labels.loc[index].where(support.loc[index]).to_csv(csv, compression="gzip")
        for name in NAMES:
            stats[name][label] = native_review(output / name / label, scores[name].loc[index], csv)
        comparison = evaluate_tails({DIRECTION: scores[EFFICIENCY], REVERSAL: scores[MOMENTUM]}, labels.loc[index])
        sleeves = comparison["sleeves"]
        comparison["sleeves"] = {EFFICIENCY: sleeves[DIRECTION], MOMENTUM: sleeves[REVERSAL]}
        tails[label] = comparison
        print("native efficiency analysis", label, flush=True)
    combined = stats[EFFICIENCY]["full"]
    shelf = tails["full"]["sleeves"]
    better = all(shelf[EFFICIENCY][side]["up_5pct"] > shelf[MOMENTUM][side]["up_5pct"]
                 and shelf[EFFICIENCY][side]["down_5pct"] <= shelf[MOMENTUM][side]["down_5pct"]
                 and shelf[EFFICIENCY][side]["median"] >= shelf[MOMENTUM][side]["median"]
                 for side in ("long", "short")) if tails["full"]["complete_dates"] >= 40 else False
    passed = bool(
        all(row["status"] == "ok" for row in stats[EFFICIENCY].values())
        and combined["ic_mean"] > .03 and combined["ir"] > .5 and combined["ic_positive_ratio"] > .55
        and combined["ic_mean"] > stats[MOMENTUM]["full"].get("ic_mean", 1)
        and all(stats[EFFICIENCY][year]["ic_mean"] > 0 for year in ("2024", "2025", "2026"))
        and better
    )
    write(HERE / "result.json", {"predictive": stats, "tails": tails, "advance": passed,
          "factor_analysis_runs": len(NAMES) * len(cohorts), "causal_prefix_reproductions": 4,
          "funded_accounts": 0, "registry": owner.health(), "orders_enabled": False})
    print({name: value["full"].get("ic_mean") for name, value in stats.items()}, tails["full"], passed)


if __name__ == "__main__":
    main()
