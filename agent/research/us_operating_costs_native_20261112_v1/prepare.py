"""Native Registry,explicit combination and diagnostics before account returns."""

from copy import deepcopy
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE, read, save, sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    p = read(HERE / "protocol.json")
    snapshot = HERE / "runtime/snapshots"
    receipt = read(snapshot / "snapshot_receipt.json")
    for path, digest in receipt["source_dependencies"].items():
        assert sha(path) == digest, path
    item = deepcopy(read(p["parent_prepared"])["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    prices = panel(p["price_label_path"])
    blocked = panel(p["nonordinary_path"])
    codes = prices.columns
    empty = lambda: pd.DataFrame(np.nan, index=dates, columns=codes)
    raw = {name: empty() for name in ["assets", "cogs", "sga"]}
    strict = empty()
    zero = empty()
    imputed = pd.DataFrame(False, index=dates, columns=codes)
    for record in read(snapshot / "snapshots.json"):
        day = pd.Timestamp(record["decision"])
        for symbol in record["symbols"]:
            for name in raw:
                raw[name].at[day, symbol] = float(record[name]) if record[name] is not None else np.nan
            strict.at[day, symbol] = record["strict_ratio"] if record["strict_ratio"] is not None else np.nan
            zero.at[day, symbol] = record["source_zero_ratio"] if record["source_zero_ratio"] is not None else np.nan
            imputed.at[day, symbol] = record["sga_imputed_for_source_formula"]
    registry = Registry()
    factor = "core_operating_cost_to_assets"
    sources = {}
    for name, mask in [("strict", strict.notna()), ("zero", zero.notna())]:
        sga = raw["sga"].mask(imputed, 0.0) if name == "zero" else raw["sga"]
        args = {
            "fund:operating_cost_cogs": raw["cogs"].where(mask),
            "fund:operating_cost_sga": sga.where(mask),
            "fund:operating_cost_assets": raw["assets"].where(mask),
        }
        sources[name] = registry.compute(factor, args)
        pd.testing.assert_frame_equal(
            sources[name], strict if name == "strict" else zero, check_exact=False, rtol=1e-12, atol=1e-12
        )
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    baseline = empty()
    for entry in bridge["sources"]:
        if entry["symbol"] in codes:
            baseline[entry["symbol"]] = panel(entry["path"])["score_monthly_baseline"].reindex(dates)
    eligible = baseline.notna()
    sources = {k: v.where(eligible) for k, v in sources.items()}
    rank = sources["strict"].rank(axis=1, pct=True)
    original_rank = baseline.rank(axis=1, pct=True)
    combined = combine_factors(
        {"baseline": original_rank, "opcost": rank},
        method="explicit",
        weights={"baseline": 0.75, "opcost": 0.25},
        standardize=False,
    ).composite
    combined = combined.where(rank.notna(), original_rank).where(eligible)
    scores = dict(
        baseline=baseline,
        strict_source=sources["strict"],
        strict_coverage=baseline.where(sources["strict"].notna()),
        zero_source=sources["zero"],
        zero_coverage=baseline.where(sources["zero"].notna()),
        blend=combined,
    )
    assert scores["strict_source"].notna().equals(scores["strict_coverage"].notna())
    assert scores["zero_source"].notna().equals(scores["zero_coverage"].notna())
    assert combined.notna().equals(eligible)
    # Raw price-only month-end labels are diagnostics,never funded returns.
    ends = pd.Series(
        [prices.index[prices.index.to_period("M") == day.to_period("M") + 1][-1] for day in dates], index=dates
    )
    labels = empty()
    for day in dates:
        end = ends.at[day]
        known = prices.loc[day:end].notna().all() & ~blocked.loc[(blocked.index > day) & (blocked.index <= end)].any()
        labels.loc[day] = (prices.loc[end] / prices.loc[day] - 1).where(known & eligible.loc[day])
    out = HERE / "runtime/inputs_recent"
    out.mkdir(exist_ok=False)
    for name, value in scores.items():
        value.to_csv(out / (name + ".csv"))
    for name, value in raw.items():
        value.to_csv(out / ("raw_" + name + ".csv"))
    imputed.to_csv(out / "source_sga_imputed.csv")
    labels.to_csv(out / "labels.csv")
    receipts = []
    for split, index in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / "diagnostics" / split
        folder.mkdir(parents=True)
        labels.reindex(index).to_csv(folder / "returns.csv")
        for name, value in scores.items():
            value.reindex(index).where(labels.reindex(index).notna()).to_csv(folder / (name + ".csv"))
            result = json.loads(
                FactorAnalysisTool().execute(
                    factor_csv=str(folder / (name + ".csv")),
                    return_csv=str(folder / "returns.csv"),
                    output_dir=str(folder / name),
                    n_groups=5,
                )
            )
            receipts.append(dict(split=split, factor=name, result=result))
    save(out / "factor_receipts.json", receipts)
    fields = {
        "strict_source": "score_monthly_opcost_strict",
        "strict_coverage": "score_monthly_opcost_strict_coverage",
        "zero_source": "score_monthly_opcost_zero",
        "zero_coverage": "score_monthly_opcost_zero_coverage",
        "blend": "score_monthly_opcost_blend",
    }
    entries = []
    for old in bridge["sources"]:
        symbol = old["symbol"]
        dest = out / (symbol + ".csv")
        with open(old["path"], newline="") as a, dest.open("w", newline="") as b:
            reader = csv.DictReader(a)
            assert not set(fields.values()) & set(reader.fieldnames)
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + list(fields.values()))
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                for policy, field in fields.items():
                    value = scores[policy].at[day, symbol] if day in dates and symbol in codes else np.nan
                    row[field] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(old["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(old)
        entry["path"] = str(dest)
        entry["columns"].update({v: v for v in fields.values()})
        entries.append(entry)
    target = out / "data_bridge.yaml"
    target.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    schedule = pd.read_csv(item["budget_path"], float_precision="round_trip")
    for policy in scores:
        schedule[policy] = schedule["adaptive"]
    schedule.to_csv(out / "budget_schedule.csv", index=False)
    item.update(
        bridge=str(target),
        bridge_sha256=sha(target),
        base_config=str(out / "base_config.json"),
        base_config_sha256=sha(out / "base_config.json"),
        input_hashes={e["path"]: sha(e["path"]) for e in entries},
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        score_policy="baseline",
    )
    dependencies = dict(receipt["source_dependencies"])
    for path in [snapshot / "snapshots.json", snapshot / "snapshot_receipt.json"] + list(HERE.glob("*.py")):
        dependencies[str(path)] = sha(path)
    for item_receipt in read(HERE / "source_receipts.json"):
        dependencies[item_receipt["path"]] = item_receipt["sha256"]
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    save(
        out / "prepared.json",
        dict(
            cohort="recent",
            protocol_sha256=sha(HERE / "protocol.json"),
            source_and_input_hashes=dependencies,
            markets={"US": item},
        ),
    )
    save(HERE / "registry_metadata.json", {factor: registry.get(factor).meta})
    save(
        HERE / "screen_summary.json",
        dict(
            issuer_month_reasons=receipt["reason_counts"],
            source_field_rows=receipt["source_field_rows"],
            strict_security_months=int(sources["strict"].notna().sum().sum()),
            source_proxy_security_months=int(sources["zero"].notna().sum().sum()),
            proxy_imputed_security_months=int((imputed & sources["zero"].notna()).sum().sum()),
            baseline_security_months=int(eligible.sum().sum()),
            native_factor_analysis_calls=len(receipts),
            diagnostic_results=receipts,
            old_quote_score_strings_preserved=True,
            coverage_controls_exact=True,
            goal_complete=False,
        ),
    )
    print("PREPARED_OPERATING_COSTS", len(dates), "decisions,18native diagnostics", flush=True)


if __name__ == "__main__":
    main()
