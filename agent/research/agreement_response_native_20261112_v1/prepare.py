"""Native Registry/explicit combination/15factor_analysis calls and CSV bridge."""

from copy import deepcopy
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    p = read(HERE / "protocol.json")
    receipt = read(HERE / "runtime/inputs/receipt.json")
    assert receipt["status"] == "complete"
    for path, digest in receipt["dependencies"].items():
        assert sha(path) == digest, path
    item = deepcopy(read(p["parent_prepared"])["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    prices = panel(p["price_label_path"])
    codes = prices.columns
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    baseline = pd.DataFrame(np.nan, index=dates, columns=codes)
    for source in bridge["sources"]:
        if source["symbol"] in codes:
            baseline[source["symbol"]] = panel(source["path"]).score_monthly_baseline.reindex(dates)
    values = {name: panel(HERE / "runtime/inputs" / (name + ".csv")) for name in ["weighted_sum", "weight_sum", "complete_windows"]}
    for frame in values.values():
        assert frame.index.equals(dates) and frame.columns.equals(codes)
    registry = Registry()
    factor_id = p["factor_ids"][0]
    raw = registry.compute(factor_id, dict(close=prices.reindex(dates), event_weighted_response_sum=values["weighted_sum"],
        event_weight_sum=values["weight_sum"], event_complete_windows=values["complete_windows"])).where(baseline.notna())
    expected = (values["weighted_sum"] / values["weight_sum"].where(values["weight_sum"].gt(0))).where(values["complete_windows"].ge(2) & baseline.notna() & prices.reindex(dates).notna())
    pd.testing.assert_frame_equal(raw, expected, check_exact=True)
    assert raw.notna().sum(axis=1).min() >= 20, "Frozen input support gate"
    assert all(np.ptp(row.dropna().to_numpy()) > 1e-12 for _, row in raw.iterrows()), "Nonvarying factor unsupported"
    rank = baseline.rank(axis=1, pct=True)
    neutral = raw.where(raw.isna(), 0.)
    ranks = {"agreement_blend": raw.rank(axis=1, pct=True), "neutral_control": neutral.rank(axis=1, pct=True)}
    scores = {"baseline": baseline}
    for name, value in ranks.items():
        combination = combine_factors({"baseline": rank, "event": value}, method="explicit",
                                     weights={"baseline": .75, "event": .25}, standardize=False).composite
        scores[name] = combination.where(raw.notna(), rank).where(baseline.notna())
        assert scores[name].notna().equals(baseline.notna())
    assert raw.notna().equals(neutral.notna())
    out = HERE / "runtime/inputs_recent"
    out.mkdir(exist_ok=False)
    panels = {factor_id: raw, "coverage_control": baseline.where(raw.notna()), **scores}
    for name, frame in panels.items():
        frame.to_csv(out / (name + ".csv"))
    labels = panel(Path(p["parent_prepared"]).parent / "labels.csv")
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    labels.to_csv(out / "labels.csv")
    diagnostics = []
    for split, subset in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / "diagnostics" / split
        folder.mkdir(parents=True)
        labels.reindex(subset).to_csv(folder / "returns.csv")
        for name, frame in panels.items():
            file = folder / (name + ".csv")
            frame.reindex(subset).where(labels.reindex(subset).notna()).to_csv(file)
            result = json.loads(FactorAnalysisTool().execute(factor_csv=str(file), return_csv=str(folder / "returns.csv"),
                                output_dir=str(folder / name), n_groups=5))
            assert result["status"] == "ok", result
            diagnostics.append(dict(split=split, factor=name, result=result))
    assert len(diagnostics) == 15
    save(out / "factor_receipts.json", diagnostics)
    save(HERE / "registry_metadata.json", {factor_id: registry.get(factor_id).meta})
    owner = HERE.parent / "topk_dropout_native_20261106_v1/filing_response.py"
    spec = importlib.util.spec_from_file_location("existing_earnings_input_owner", owner)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    validation = read(HERE.parent / "company_finbert_text_native_20261112_v1/validation_protocol.json")
    manifest_path = Path(validation["event_manifest"])
    spy_source, = [s for s in bridge["sources"] if s["symbol"] == "SPY.US"]
    filing = registry.compute("core_filing_response_excess_return", module.window_panels(prices, panel(spy_source["path"]).close, baseline, read(manifest_path)))
    correlations = pd.DataFrame({name: raw.corrwith(frame, axis=1, method="spearman").replace([np.inf,-np.inf],np.nan)
        for name, frame in {"baseline":baseline,"existing_earnings_response":filing}.items()})
    correlations.to_csv(out / "raw_factor_correlations.csv")
    assert not any(abs(float(correlations[c].mean())) >= .99 for c in correlations if correlations[c].notna().any()), "Duplicate source characteristic"
    fields = {name: "score_monthly_" + name for name in ("agreement_blend", "neutral_control")}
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
                    value = scores[policy].at[day,old["symbol"]] if day in dates and old["symbol"] in codes else np.nan
                    row[field] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(old["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):
                assert all(after[k] == v for k,v in before.items())
        entry = deepcopy(old)
        entry["path"] = str(dest)
        entry["columns"].update({field:field for field in fields.values()})
        entries.append(entry)
    target = out / "data_bridge.yaml"
    target.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    budget = pd.read_csv(item["budget_path"],float_precision="round_trip")
    for name in scores:
        budget[name] = budget.adaptive
    budget.to_csv(out / "budget_schedule.csv",index=False)
    item.update(bridge=str(target),bridge_sha256=sha(target),base_config=str(out/"base_config.json"),base_config_sha256=sha(out/"base_config.json"),
                budget_path=str(out/"budget_schedule.csv"),budget_sha256=sha(out/"budget_schedule.csv"),input_hashes={s["path"]:sha(s["path"]) for s in entries})
    dependencies = dict(receipt["dependencies"])
    for file in list(HERE.glob("*.py")) + [owner, manifest_path, HERE/"evaluation_contract.json", HERE/"runtime/inputs/receipt.json",
        out/(factor_id+".csv"), out/"budget_schedule.csv", ROOT/"agent/src/quantlib/combination.py", ROOT/"agent/src/tools/factor_analysis_tool.py"]:
        dependencies[str(file)] = sha(file)
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    save(out/"prepared.json",dict(cohort="recent",protocol_sha256=sha(HERE/"protocol.json"),source_and_input_hashes=dependencies,markets={"US":item}))
    save(HERE/"screen_summary.json",dict(native_factor_analysis_calls=15,min_known_stocks=int(raw.notna().sum(axis=1).min()),max_known_stocks=int(raw.notna().sum(axis=1).max()),
        factor_definition_reused_not_new_registry_alpha=True,all_previous_quote_strings_preserved=True,all_adaptive_budgets_unchanged=True,
        mean_correlations={c:float(correlations[c].mean()) for c in correlations},goal_complete=False))
    print("PREPARED_AGREEMENT",len(diagnostics),"native diagnostics;",int(raw.notna().sum(axis=1).min()),"minimum stocks",flush=True)


if __name__ == "__main__":
    main()
