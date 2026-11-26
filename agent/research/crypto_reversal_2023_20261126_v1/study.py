"""Check fixed 20-day and one-day reversals on an earlier calendar."""

from pathlib import Path
import shutil
import sys

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from crypto_direction_2024_20261126_v1.study import (
    AGENT, DAY, DIRECTION, REVERSAL, SOURCE, Registry, checked, daily_input,
    evaluate_tails, native_review, read, receipt, write,
)


CANDIDATE = "core_crypto_comom_reversal"
CONTROL = REVERSAL
DEFINITIONS = [
    HERE.parent / "crypto_comomentum_20261126_v1/zoo/core/crypto_comom_reversal.py",
    HERE.parent / "crypto_direction_2024_20261126_v1/crypto_day_reversal_control.py",
]


def passes(metrics, tails):
    candidate = metrics[CANDIDATE]["full"]
    baseline = metrics[CONTROL]["full"]
    tail_gates = {}
    for side in ("long", "short"):
        a, b = (tails["sleeves"][name][side] for name in (CANDIDATE, CONTROL))
        tail_gates[side] = all((a["up_5pct"] > b["up_5pct"], a["down_5pct"] <= b["down_5pct"],
                                a["median"] >= b["median"]))
    return {
        "all_native_statuses_ok": all(row["status"] == "ok" for metric in metrics.values()
                                      for row in metric.values()),
        "rank_ic_exceeds_floor_and_control": candidate["ic_mean"] > max(.03, baseline["ic_mean"]),
        "positive_in_both_segments": all(metrics[CANDIDATE][name]["ic_mean"] > 0
                                         for name in ("jun_sep", "oct_dec")),
        "ir_above_floor": candidate["ir"] > .5,
        "positive_ic_share": candidate["ic_positive_ratio"] > .55,
        "minimum_paired_dates": tails["complete_dates"] >= 40,
        "tails": all(tail_gates.values()),
    }


def main():
    output = HERE / "diagnostics"
    zoo = output / "zoo"
    (zoo / "core").mkdir(parents=True)
    input_files = [HERE / "protocol.json", Path(__file__), SOURCE, *DEFINITIONS,
                   HERE.parent / "crypto_direction_2024_20261126_v1/study.py",
                   AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
                   AGENT / "src/tools/factor_analysis_tool.py"]
    write(HERE / "freeze.json", {"sources": [receipt(path) for path in input_files],
                                 "economics_observed_at_freeze": False})
    for path in DEFINITIONS:
        shutil.copyfile(path, zoo / "core" / path.name)
    source = read(SOURCE)
    checked(source["source_builder"])
    panel, opens = daily_input(source)
    assert pd.Timestamp(source["start"]) == pd.Timestamp("2023-06-01", tz="UTC")
    before_2024 = pd.Timestamp("2024-01-01", tz="UTC")
    closes = panel["close"].loc[panel["close"].index < before_2024]
    opens = opens.loc[opens.index < before_2024]
    registry = Registry(zoo_root=zoo)
    assert set(registry.list()) == {CANDIDATE, CONTROL} and not registry.health()["failed"]
    scores = {name: registry.compute(name, {"close": closes}) for name in (CANDIDATE, CONTROL)}
    split = pd.Timestamp("2023-10-01", tz="UTC")
    for name, frame in scores.items():
        prefix = registry.compute(name, {"close": closes.loc[:split]})
        pd.testing.assert_frame_equal(prefix, frame.loc[:split], check_exact=True)
    labels = opens.shift(-6).div(opens.shift(-1)) - 1
    common = (labels.notna() & scores[CANDIDATE].notna() & scores[CONTROL].notna()
              & panel["members"].loc[closes.index].eq(1))
    common["BTC/USDT:USDT"] = False
    scores = {name: values.where(common) for name, values in scores.items()}
    labels = labels.where(common)
    grid = pd.date_range(source["start"], before_2024, freq="5D")
    grid = grid[grid + 6 * DAY < before_2024]
    dates = grid[common.loc[grid].sum(axis=1).ge(40)]
    assert len(dates) >= 40 and (dates + 6 * DAY < before_2024).all()
    cohorts = {"full": dates, "jun_sep": dates[dates < split], "oct_dec": dates[dates >= split]}
    metrics = {name: {} for name in scores}
    tails = {}
    for period, index in cohorts.items():
        labels_csv = output / f"{period}_labels.csv.gz"
        labels.loc[index].to_csv(labels_csv, compression="gzip")
        for name, values in scores.items():
            metrics[name][period] = native_review(output / name / period, values.loc[index], labels_csv)
        comparison = evaluate_tails({DIRECTION: scores[CANDIDATE], REVERSAL: scores[CONTROL]},
                                    labels.loc[index])
        sleeves = comparison["sleeves"]
        comparison["sleeves"] = {CANDIDATE: sleeves[DIRECTION], CONTROL: sleeves[REVERSAL]}
        tails[period] = comparison
        assert comparison["complete_dates"] == len(index)
    gates = passes(metrics, tails["full"])
    write(HERE / "result.json", {"predictive": metrics, "tails": tails, "gates": gates,
                                 "advance": all(gates.values()), "unfunded": True,
                                 "native_factor_analysis_runs": 6, "causal_prefix_reproductions": 2,
                                 "dates": [date.isoformat() for date in dates],
                                 "orders_enabled": False})
    print("2023 reversal", len(dates), "advance", all(gates.values()), flush=True)


if __name__ == "__main__":
    main()
