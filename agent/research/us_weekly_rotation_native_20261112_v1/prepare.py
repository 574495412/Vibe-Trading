"""Registry/features/native diagnostics and quote preparation,never portfolio NAV."""

from copy import deepcopy
import csv
import json
from pathlib import Path

import pandas as pd
import pyarrow.dataset as ds
import yaml

from common import HERE, read, save, sha
from backtest.loaders.weekly_rotation_inputs import weekly_rotation_inputs, weekly_wrap_calendar
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    parent = read(Path(protocol["parent_prepared"]))
    item = deepcopy(parent["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    for field, key in [
        ("bridge", "bridge_sha256"),
        ("base_config", "base_config_sha256"),
        ("budget_path", "budget_sha256"),
    ]:
        assert sha(item[field]) == item[key]
    out = HERE / "runtime/inputs_recent"
    out.mkdir(exist_ok=False)
    price = panel(protocol["unit_price_path"])
    blocked = panel(protocol["nonordinary_path"])
    assert all(pd.api.types.is_bool_dtype(d) for d in blocked.dtypes)
    dates, codes = price.index, price.columns
    assert len(codes) == 495
    raw = (
        ds.dataset(protocol["nominal_path"])
        .to_table(
            columns=["historical_symbol", "date", "nominal_candidate_close"],
            filter=ds.field("historical_symbol").isin([s[:-3] for s in codes]),
        )
        .to_pandas()
    )
    raw["date"] = pd.to_datetime(raw.date)
    raw["value"] = pd.to_numeric(raw.nominal_candidate_close)
    nominal = (
        raw.pivot(index="date", columns="historical_symbol", values="value")
        .rename(columns=lambda s: s + ".US")
        .reindex(index=dates, columns=codes)
        .rename_axis(index=None, columns=None)
    )
    spy = panel(protocol["spy_path"]).close.reindex(dates)
    features = weekly_rotation_inputs(price, nominal, blocked, spy)
    registry = Registry()
    inputs = dict(close=nominal, source_momentum200=features["momentum200"], source_rsi3=features["source_rsi3"])
    factors = {name: registry.compute(name, inputs) for name in protocol["factor_ids"]}
    save(HERE / "registry_metadata.json", {name: registry.get(name).meta for name in protocol["factor_ids"]})
    weekly = weekly_wrap_calendar(dates, "2023-04-03", "2026-09-30")
    assert weekly["decisions"][0] == "2023-03-31" and weekly["executions"][0] == "2023-04-03"
    item["calendars"]["weekly"] = weekly
    decisions = pd.DatetimeIndex(weekly["decisions"])
    source = factors["core_source_momentum_200"].reindex(decisions)
    source.to_csv(out / "source_scores.csv")
    features["source_rsi3"].reindex(decisions).to_csv(out / "source_rsi3.csv")
    features["market_allowed"].reindex(decisions).to_csv(out / "market_allowed.csv")
    # All5future intervals require real observations and no nonordinary event.
    labels = price.shift(-5) / price - 1.0
    valid = pd.DataFrame(True, index=dates, columns=codes)
    for lag in range(6):
        valid &= price.shift(-lag).notna()
    for lag in range(1, 6):
        valid &= ~blocked.shift(-lag, fill_value=True)
    labels = labels.where(valid & factors["core_source_momentum_200"].notna())
    receipts = []
    for split, index in [
        ("all", decisions),
        ("first_half", decisions[decisions < "2025-01-01"]),
        ("second_half", decisions[decisions >= "2025-01-01"]),
    ]:
        folder = out / "diagnostics" / split
        folder.mkdir(parents=True)
        labels.reindex(index).to_csv(folder / "returns.csv")
        for name, values in factors.items():
            values.reindex(index).where(labels.reindex(index).notna()).to_csv(folder / (name + ".csv"))
            result = json.loads(
                FactorAnalysisTool().execute(
                    factor_csv=str(folder / (name + ".csv")),
                    return_csv=str(folder / "returns.csv"),
                    output_dir=str(folder / name),
                    n_groups=5,
                )
            )
            assert result["status"] == "ok", result
            receipts.append(dict(split=split, factor=name, result=result))
    save(out / "factor_receipts.json", receipts)
    cutoff = pd.Timestamp("2024-12-31")
    changed = price.copy()
    changed.loc[changed.index > cutoff] *= 11.0
    altered = weekly_rotation_inputs(changed, nominal, blocked, spy)
    for key in ("momentum200", "source_rsi3"):
        pd.testing.assert_frame_equal(features[key].loc[:cutoff], altered[key].loc[:cutoff], check_exact=True)
    entries = []
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    extra = ["score_weekly_rotation", "decision_rotation_weekly", "rotation_rsi3", "rotation_market_allowed"]
    for old in bridge["sources"]:
        symbol = old["symbol"]
        dest = out / (symbol + ".csv")
        with open(old["path"], newline="") as a, dest.open("w", newline="") as b:
            reader = csv.DictReader(a)
            assert not set(extra) & set(reader.fieldnames)
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + extra)
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                row["score_weekly_rotation"] = ""
                row["rotation_rsi3"] = ""
                row["rotation_market_allowed"] = ""
                if symbol in codes and day in dates:
                    for field, key in [("score_weekly_rotation", "momentum200"), ("rotation_rsi3", "source_rsi3")]:
                        v = features[key].at[day, symbol]
                        row[field] = repr(float(v)) if pd.notna(v) else ""
                    gate = features["market_allowed"].at[day]
                    row["rotation_market_allowed"] = repr(float(gate)) if pd.notna(gate) else ""
                row["decision_rotation_weekly"] = "1" if day in decisions else "0"
                writer.writerow(row)
        with open(old["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(old)
        entry["path"] = str(dest)
        entry["columns"].update({key: key for key in extra})
        entries.append(entry)
    target_bridge = out / "data_bridge.yaml"
    target_bridge.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    budget = pd.read_csv(item["budget_path"], float_precision="round_trip")
    budget["baseline"] = budget["adaptive"]
    budget["full_control"] = 1.0
    budget.to_csv(out / "budget_schedule.csv", index=False)
    item.update(
        bridge=str(target_bridge),
        bridge_sha256=sha(target_bridge),
        base_config=str(out / "base_config.json"),
        base_config_sha256=sha(out / "base_config.json"),
        input_hashes={e["path"]: sha(e["path"]) for e in entries},
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        score_policy="baseline",
    )
    deps = dict(protocol["inputs"])
    for path in [
        Path(__file__),
        HERE / "run_native.py",
        HERE / "signal_engine.py",
        HERE / "target_audit.py",
        HERE / "audit_cash.py",
        HERE / "baseline_target_audit.py",
        HERE / "common.py",
    ]:
        deps[str(path)] = sha(path)
    for receipt in read(HERE / "source_receipts.json"):
        deps[receipt["path"]] = receipt["sha256"]
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(
        out / "prepared.json",
        dict(
            cohort="recent",
            protocol_sha256=sha(HERE / "protocol.json"),
            source_and_input_hashes=deps,
            markets={"US": item},
        ),
    )
    save(
        HERE / "screen_summary.json",
        dict(
            diagnostic_results=[dict(split=r["split"], factor=r["factor"], **r["result"]) for r in receipts],
            weekly_decisions=len(decisions),
            market_off_decisions=int(features["market_allowed"].reindex(decisions).eq(False).sum()),
            complete_feature_states=int(source.notna().sum().sum()),
            original_quote_score_strings_unchanged=True,
            future_feature_perturbation_prefix_exact=True,
            label_horizon_sessions=5,
            holiday_adjacent_weekly_labels_may_overlap=True,
            independent_oos=False,
            goal_complete=False,
        ),
    )
    print("PREPARED_WEEKLY_ROTATION", len(decisions), "decisions,6native diagnostics", flush=True)


if __name__ == "__main__":
    main()
