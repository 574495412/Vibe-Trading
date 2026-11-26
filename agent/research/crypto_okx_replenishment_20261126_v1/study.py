"""Run native factor evaluation on cross-venue OKX replenishment measurements."""

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from capture import BOOK_CUTOFF, HERE, MATCH, RECOVERY, START_PADDING, dates
from crypto_panic_rebound_20261126_v1.study import (
    Registry, checked, native_review, price_input, read, receipt, symbol_file, write,
)


MINUTES5 = pd.Timedelta(minutes=5)
HORIZONS = {"4h": pd.Timedelta(hours=4), "24h": pd.Timedelta(days=1)}
NAMES = tuple(f"core_okx_{label}" for label in ("recovery", "flow", "momentum"))


def reconstruct_receipts(frozen, inputs):
    output, quality = {}, {}
    for day, expected in dates(frozen):
        year = str(day.year)
        if year not in output:
            output[year], quality[year] = [], Counter()
        tape = read(checked(inputs["days"][day.date().isoformat()]))
        assert tape["input_anchor"] == inputs["frozen"]
        assert [row["pair"] for row in tape["rows"]] == expected
        midnight = int(day.timestamp() * 1000)
        for row in tape["rows"]:
            quality[year][row["status"]] += 1
            if row["status"] != "ok":
                continue
            assert midnight <= row["book"]["initial_snapshot_ms"] < midnight + START_PADDING
            assert row["book"]["last_seen_ms"] > midnight + BOOK_CUTOFF
            assert row["trade"]["last_seen_ms"] > midnight + BOOK_CUTOFF - MATCH - RECOVERY
            quality[year][row["trade"]["format"]] += 1
            quality[year]["prefix_bytes"] += row["book"]["transferred_bytes"] + row["trade"]["transferred_bytes"]
            if row["recovery"] is not None:
                assert -1 <= row["recovery"] <= 1 and -1 <= row["flow"] <= 1
                output[year].append({"pair": row["pair"], "time": day + MINUTES5,
                                     "flow": row["flow"], "recovery": row["recovery"]})
                quality[year]["valid_scores"] += 1
    return output, quality


def assemble(plan, tape):
    frame = pd.DataFrame(tape).set_index(["time", "pair"]).sort_index()
    recovery, flow = (frame[field].unstack() for field in ("recovery", "flow"))
    assert frame.index.is_unique
    fingerprints = read(checked(plan["data_receipts"]))
    clocks = recovery.index
    labels = {name: {} for name in HORIZONS}
    close, momentum = {}, {}
    for pair in recovery.columns:
        filename = symbol_file(pair, "5m")
        data = price_input(checked({"path": str(Path(plan["datadir"]) / filename),
                                    "sha256": fingerprints[filename]}), ["open", "close", "volume"])
        data = data.loc[data["volume"].gt(0)]
        reference = data["close"].reindex(clocks - MINUTES5).set_axis(clocks)
        previous = data["close"].reindex(clocks - 2 * MINUTES5).set_axis(clocks)
        entry = data["open"].reindex(clocks + MINUTES5).set_axis(clocks)
        close[pair] = reference
        momentum[pair] = np.log(reference.div(previous))
        for name, length in HORIZONS.items():
            exit_ = data["open"].reindex(clocks + MINUTES5 + length).set_axis(clocks)
            labels[name][pair] = exit_.div(entry).sub(1)
    features = {name: data for name, data in (
        ("recovery", recovery), ("flow", flow), ("close", pd.DataFrame(close, index=clocks)),
        ("momentum", pd.DataFrame(momentum, index=clocks)),
    )}
    common = features["recovery"].notna() & features["flow"].notna() & features["momentum"].notna()
    supported = common.sum(axis=1).ge(12)
    filtered = {key: data.where(common).loc[supported] for key, data in features.items()}
    targets = {key: pd.DataFrame(data, index=clocks).where(common).loc[supported]
               for key, data in labels.items()}
    return filtered, targets


def comparable_payoff(scores, target):
    matched = []
    positions = {name: [] for name in NAMES}
    for clock, row in target.iterrows():
        chosen = {name: row.reindex(frame.loc[clock].nlargest(4).index).to_numpy()
                  for name, frame in scores.items()}
        if not all(len(numbers) == 4 and np.isfinite(numbers).all() for numbers in chosen.values()):
            continue
        matched.append(clock.isoformat())
        for name, numbers in chosen.items():
            positions[name].extend(numbers)
    by_cost = {}
    for bp in (8, 15):
        cost = bp / 10000
        net = {key: (1 + np.asarray(raw)) * (1 - cost) / (1 + cost) - 1
               for key, raw in positions.items()}
        by_cost[str(bp)] = {key: {
            "n": len(values), "mean": float(values.mean()), "up_5pct": float((values >= .05).mean()),
            "down_5pct": float((values <= -.05).mean()),
        } if len(values) else {"n": 0} for key, values in net.items()}
    return {"matched": matched, "by_cost": by_cost}


def passed(report, years):
    candidate, *controls = NAMES
    native = report["native"]
    tails = report["tails"]
    score = lambda period, name: native[period][name].get("ic_mean") or 0
    check = {
        "all_native_ok": all(row["status"] == "ok" for per in native.values() for row in per.values()),
        "pooled_ic": score("full", candidate) > max(.02, *(score("full", x) for x in controls)),
        "pooled_ir": (native["full"][candidate].get("ir") or 0) > .15,
    }
    for year in years:
        check[f"{year}_positive_ic"] = score(year, candidate) > 0
        check[f"{year}_sample_count"] = len(tails[year]["matched"]) >= 16
        for bp, metrics in tails[year]["by_cost"].items():
            row = metrics[candidate]
            check[f"{year}_{bp}bp"] = row["n"] > 0 and (
                row["mean"] > max(0, *(metrics[key]["mean"] for key in controls))
                and row["up_5pct"] > max(metrics[key]["up_5pct"] for key in controls)
                and row["down_5pct"] <= max(metrics[key]["down_5pct"] for key in controls)
            )
    return check


def main():
    inputs = read(HERE / "inputs.json")
    frozen = read(checked(inputs["frozen"]))
    for item in frozen["source_files"]:
        checked(item)
    source, coverage = reconstruct_receipts(frozen, inputs)
    registry = Registry(zoo_root=HERE / "zoo")
    assert set(registry.list()) == set(NAMES) and not registry.health()["failed"], registry.health()
    scores_by_year, labels_by_year = {}, {}
    for year, path in frozen["market_plans"].items():
        features, labels = assemble(read(checked(path)), source[year])
        scores_by_year[year] = {name: registry.compute(name, features) for name in NAMES}
        labels_by_year[year] = labels
        assert all(score.notna().equals(features["close"].notna()) for score in scores_by_year[year].values())
    groups = {**scores_by_year, "full": {
        name: pd.concat([scores[name] for scores in scores_by_year.values()]).sort_index(axis=1)
        for name in NAMES}}
    summaries = {}
    diag = HERE / "diagnostics"
    diag.mkdir(exist_ok=False)
    runs = 0
    for h in HORIZONS:
        summaries[h] = {"native": {}, "tails": {}}
        for cohort, scores in groups.items():
            target = (labels_by_year[cohort][h] if cohort != "full" else pd.concat(
                [labels[h] for labels in labels_by_year.values()]).sort_index(axis=1))
            folder = diag / h / cohort
            folder.mkdir(parents=True)
            price = folder / "labels.csv.gz"
            target.to_csv(price, compression="gzip")
            summaries[h]["native"][cohort] = {name: native_review(folder / name, x, price)
                                               for name, x in scores.items()}
            summaries[h]["tails"][cohort] = comparable_payoff(scores, target)
            runs += len(scores)
    checks = passed(summaries["4h"], scores_by_year)
    write(HERE / "result.json", {"source": receipt(HERE / "inputs.json"), "coverage": coverage,
                                 "horizons": summaries, "checks": checks, "advance": all(checks.values()),
                                 "native_factor_analysis_runs": runs, "funded_accounts": 0})
    print("advance", all(checks.values()), flush=True)


if __name__ == "__main__":
    main()
