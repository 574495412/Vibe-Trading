"""Native NT factor, explicit blends and diagnostic panels before account results."""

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
    receipt = read(HERE / "runtime/inputs/receipt.json")
    for path, digest in receipt["dependencies"].items():
        assert sha(path) == digest, path
    parent = read(p["parent_prepared"])["markets"]["US"]
    item = deepcopy(parent)
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    prices = panel(p["price_label_path"])
    codes = prices.columns
    presence = pd.DataFrame(np.nan, index=dates, columns=codes)
    for row in read(HERE / "runtime/inputs/snapshots.json"):
        for symbol in row["symbols"]:
            presence.at[pd.Timestamp(row["decision"]), symbol] = (
                row["nt_presence"] if row["nt_presence"] is not None else np.nan
            )
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    baseline = presence.copy() * np.nan
    for source in bridge["sources"]:
        if source["symbol"] in codes:
            baseline[source["symbol"]] = panel(source["path"]).score_monthly_baseline.reindex(dates)
    factor_id = p["factor_ids"][0]
    registry = Registry()
    raw = registry.compute(factor_id, {"close": prices.reindex(dates), "nt_notification_presence": presence}).where(
        baseline.notna()
    )
    expected = -presence.where(baseline.notna() & prices.reindex(dates).notna())
    pd.testing.assert_frame_equal(raw, expected, check_exact=True)
    rank = baseline.rank(axis=1, pct=True)
    event_rank = raw.rank(axis=1, pct=True)
    blend = combine_factors(
        {"baseline": rank, "nt": event_rank},
        method="explicit",
        weights={"baseline": 0.75, "nt": 0.25},
        standardize=False,
    ).composite
    blend = blend.where(raw.notna(), rank).where(baseline.notna())
    priority = (rank + 2 * raw).where(raw.notna(), rank).where(baseline.notna())
    assert blend.notna().equals(baseline.notna()) and priority.notna().equals(baseline.notna())
    scores = {"baseline": baseline, "nt_priority": priority, "nt_blend": blend}
    coverage = baseline.where(raw.notna())
    labels_path = Path(p["parent_prepared"]).parent / "labels.csv"
    labels = panel(labels_path)
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    out = HERE / "runtime/inputs_recent"
    out.mkdir(exist_ok=False)
    for name, value in {factor_id: raw, "nt_presence": presence, "coverage_control": coverage, **scores}.items():
        value.to_csv(out / (name + ".csv"))
    labels.to_csv(out / "labels.csv")
    receipts = []
    for split, index in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / "diagnostics" / split
        folder.mkdir(parents=True)
        labels.reindex(index).to_csv(folder / "returns.csv")
        for name, value in {factor_id: raw, "coverage_control": coverage, **scores}.items():
            value.reindex(index).where(labels.reindex(index).notna()).to_csv(folder / (name + ".csv"))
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
    save(HERE / "registry_metadata.json", {factor_id: registry.get(factor_id).meta})
    correlations = {}
    for name, value in {
        "baseline": baseline,
        "cost_strict": panel(Path(p["parent_prepared"]).parent / "strict_source.csv"),
        "old_news_coverage": panel(
            HERE.parent / "company_news_daily_native_20261112_v1/runtime/inputs_recent/raw_coverage.csv"
        ),
        "old_news_tone": panel(
            HERE.parent / "company_news_daily_native_20261112_v1/runtime/inputs_recent/raw_tone.csv"
        ),
    }.items():
        correlations[name] = raw.corrwith(value, axis=1, method="spearman").replace([np.inf, -np.inf], np.nan)
    corr = pd.DataFrame(correlations)
    corr.to_csv(out / "raw_factor_correlations.csv")
    assert not any(abs(float(corr[k].mean())) >= 0.99 for k in corr if corr[k].notna().any()), (
        "Duplicate characteristic"
    )
    fields = {"nt_priority": "score_monthly_nt_priority", "nt_blend": "score_monthly_nt_blend"}
    entries = []
    for old in bridge["sources"]:
        dest = out / (old["symbol"] + ".csv")
        with open(old["path"], newline="") as a, dest.open("w", newline="") as b:
            reader = csv.DictReader(a)
            assert not set(fields.values()) & set(reader.fieldnames)
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + list(fields.values()))
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                for policy, field in fields.items():
                    value = scores[policy].at[day, old["symbol"]] if day in dates and old["symbol"] in codes else np.nan
                    row[field] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(old["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(old)
        entry["path"] = str(dest)
        entry["columns"].update({field: field for field in fields.values()})
        entries.append(entry)
    target = out / "data_bridge.yaml"
    target.write_text(yaml.safe_dump({"sources": entries}, sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    budget = pd.read_csv(item["budget_path"], float_precision="round_trip")
    for name in scores:
        budget[name] = budget.adaptive
    budget.to_csv(out / "budget_schedule.csv", index=False)
    item.update(
        bridge=str(target),
        bridge_sha256=sha(target),
        base_config=str(out / "base_config.json"),
        base_config_sha256=sha(out / "base_config.json"),
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        input_hashes={e["path"]: sha(e["path"]) for e in entries},
    )
    deps = dict(receipt["dependencies"])
    deps.update(
        {
            str(path): sha(path)
            for path in [
                labels_path,
                HERE / "runtime/inputs/receipt.json",
                HERE / "runtime/inputs/snapshots.json",
                out / "budget_schedule.csv",
            ]
            + list(HERE.glob("*.py"))
        }
    )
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
    counts = (presence.eq(1) & baseline.notna()).sum(axis=1)
    save(
        HERE / "screen_summary.json",
        dict(
            native_factor_analysis_calls=len(receipts),
            diagnostic_results=receipts,
            issuer_status_counts=receipt["snapshot_status_counts"],
            finite_stock_months=int(raw.notna().sum().sum()),
            positive_risk_stock_months=int((presence.eq(1) & baseline.notna()).sum().sum()),
            affected_stocks_per_decision=counts.tolist(),
            unknown_factor_stock_months=int((raw.isna() & baseline.notna()).sum().sum()),
            raw_factor_correlations={k: float(corr[k].mean()) if corr[k].notna().any() else None for k in corr},
            tie_limitation="Binary factor has many equal non-event values;five-way native grouped returns split ties and are not broad ranking evidence",
            old_quote_and_score_strings_preserved=True,
            eligibility_and_adaptive_budgets_unchanged=True,
            goal_complete=False,
        ),
    )
    print(
        "PREPARED_NT_FACTOR",
        len(receipts),
        "diagnostics;",
        int((presence.eq(1) & baseline.notna()).sum().sum()),
        "risk stock-months",
        flush=True,
    )


if __name__ == "__main__":
    main()
