"""Registry and true discrete-group evaluation before native account staging."""
from copy import deepcopy
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from backtest.loaders.momrev_inputs import momrev_monthly_inputs
from src.factors.registry import Registry, RegistryError
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items(): assert sha(path) == digest, path
    item = deepcopy(read(protocol["parent_prepared"])["markets"]["US"])
    for path, digest in item["input_hashes"].items(): assert sha(path) == digest, path
    price, blocked = panel(protocol["price_path"]), panel(protocol["blocked_path"])
    assert all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes)
    dates = pd.DatetimeIndex(item["calendars"]["monthly"]["decisions"])
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    baseline = pd.DataFrame(np.nan, index=dates, columns=price.columns)
    for entry in bridge["sources"]:
        if entry["symbol"] in baseline: baseline[entry["symbol"]] = panel(entry["path"]).score_monthly_baseline.reindex(dates)
    native = momrev_monthly_inputs(price, blocked, dates, baseline.notna())
    inputs = native["panel"]
    out = HERE / "runtime/inputs_recent"; out.mkdir(parents=True, exist_ok=False)
    for key, value in inputs.items(): value.to_csv(out / (key + ".csv"))
    native["monthly_close"].to_csv(out / "monthly_close.csv")
    native["monthly_return"].to_csv(out / "monthly_return.csv")
    registry = Registry(); factor = protocol["factor_ids"][0]
    save(HERE / "registry_metadata.json", registry.get(factor).meta)
    try:
        raw = registry.compute(factor, inputs).where(baseline.notna())
    except RegistryError as exc:
        save(HERE / "results.json", dict(status="native_registry_input_rejected", reason=str(exc),
             native_factor_analysis_calls=0, native_attempts=0, actual_initial_bench_rows=0,
             goal_complete=False, production_eligible=False, no_sparse_gate_override=True))
        print("NATIVE_REGISTRY_INPUT_REJECTED", str(exc), flush=True)
        return
    raw.to_csv(out / "raw.csv")
    cutoff = dates[21]
    changed = price.copy(); changed.loc[price.index > cutoff] *= 7
    future = momrev_monthly_inputs(changed, blocked, dates, baseline.notna())["panel"]
    truncated = momrev_monthly_inputs(price.loc[:cutoff], blocked.loc[:cutoff], dates[:22], baseline.notna().iloc[:22])["panel"]
    for key in inputs:
        pd.testing.assert_frame_equal(inputs[key].loc[:cutoff], future[key].loc[:cutoff], check_exact=True)
        pd.testing.assert_frame_equal(inputs[key].loc[:cutoff], truncated[key], check_exact=True)
    pd.testing.assert_frame_equal(raw.loc[:cutoff], registry.compute(factor, future).loc[:cutoff], check_exact=True)
    checked = 0
    monthly = native["monthly_close"]
    for day in dates:
        month = day.to_period("M")
        for symbol in price.columns:
            for name, lags in [("momrev_short_momentum", range(1, 6)), ("momrev_old_momentum", range(13, 37))]:
                value = inputs[name].at[day, symbol]
                if pd.notna(value):
                    fractions = [monthly.at[month-k, symbol]/monthly.at[month-k-1, symbol] for k in lags]
                    assert abs(float(np.prod(fractions))-1.-value) < 1e-10
                    checked += 1
    rank = baseline.rank(axis=1, pct=True)
    scores = dict(baseline=baseline)
    for policy, characteristic in [("blend", raw), ("neutral", raw*0)]:
        combined = combine_factors({"baseline": rank, "source": characteristic.rank(axis=1, pct=True)},
                    method="explicit", weights={"baseline": .75, "source": .25}, standardize=False).composite
        scores[policy] = combined.where(raw.notna(), rank).where(baseline.notna())
        pd.testing.assert_frame_equal(scores[policy].notna(), baseline.notna(), check_exact=True)
    labels = panel(protocol["label_path"])
    assert labels.index.equals(dates) and labels.columns.equals(price.columns)
    diagnostics = dict(raw=raw, coverage_baseline=baseline.where(raw.notna()), **scores)
    labels.to_csv(out / "labels.csv")
    for name, values in diagnostics.items(): values.to_csv(out / (name + ".csv"))
    receipts = []
    for split, subset in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / "diagnostics" / split; folder.mkdir(parents=True)
        labels.loc[subset].to_csv(folder / "returns.csv")
        for name, values in diagnostics.items():
            values.loc[subset].where(labels.loc[subset].notna()).to_csv(folder / (name + ".csv"))
            options = dict(n_groups=2, group_values=[0., 1.]) if name == "raw" else dict(n_groups=5)
            response = json.loads(FactorAnalysisTool().execute(
                factor_csv=str(folder / (name + ".csv")), return_csv=str(folder / "returns.csv"),
                output_dir=str(folder / name), **options))
            receipts.append(dict(split=split, factor=name, result=response))
            save(out / "factor_receipts.json", receipts)
            assert response["status"] == "ok", response
    assert len(receipts) == 15
    base_rank = baseline.rank(axis=1)
    correlations = raw.corrwith(base_rank, axis=1, method="spearman").dropna()
    summary = dict(native_factor_analysis_calls=15, monthly_decisions=42, source_finite_cells=int(raw.notna().to_numpy().sum()),
         source_long_cells=int(raw.eq(1).to_numpy().sum()), source_short_label_cells=int(raw.eq(0).to_numpy().sum()),
         input_known_and_eligible_cells=int(inputs["selection_eligible"].to_numpy().sum()),
         independent_source_return_products_checked=checked, future_and_truncated_prefix_invariant=True,
         source_group_values=[0., 1.], raw_group_membership_not_equal_count_quantiles=True,
         mean_rank_correlation_with_baseline=float(correlations.mean()) if len(correlations) else None,
         near_duplicate_months=int(correlations.abs().gt(.99).sum()), no_missing_return_zero_fill=True,
         source_char_only_not_author_portfolio=True, baseline_eligibility_and_budget_unchanged=True,
         new_registry_definitions=1, core_inventory=87, independent_oos=False, goal_complete=False)
    save(HERE / "screen_summary.json", dict(input_verification=summary, diagnostics=receipts))
    budget = pd.read_csv(item["budget_path"], float_precision="round_trip")
    for name in scores: budget[name] = budget.adaptive
    budget.to_csv(out / "budget_schedule.csv", index=False)
    entries = []
    for old in bridge["sources"]:
        entry = deepcopy(old); symbol = old["symbol"]; target = out / (symbol + ".csv")
        with open(old["path"], newline="") as origin, target.open("w", newline="") as sink:
            reader = csv.DictReader(origin)
            writer = csv.DictWriter(sink, fieldnames=reader.fieldnames+["score_monthly_momrev_blend", "score_monthly_momrev_neutral"])
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                for policy in ["blend", "neutral"]:
                    value = scores[policy].at[day, symbol] if day in dates and symbol in scores[policy] else np.nan
                    row["score_monthly_momrev_"+policy] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(old["path"], newline="") as a, target.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True): assert all(after[k] == v for k,v in before.items())
        entry["path"] = str(target)
        entry["columns"].update({"score_monthly_blend":"score_monthly_momrev_blend", "score_monthly_neutral":"score_monthly_momrev_neutral"})
        entries.append(entry)
    target_bridge = out / "data_bridge.yaml"; target_bridge.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    base = out / "base_config.json"; base.write_bytes(Path(item["base_config"]).read_bytes())
    item.update(bridge=str(target_bridge), bridge_sha256=sha(target_bridge), base_config=str(base), base_config_sha256=sha(base),
                budget_path=str(out/"budget_schedule.csv"), budget_sha256=sha(out/"budget_schedule.csv"),
                input_hashes={x["path"]:sha(x["path"]) for x in entries}, score_policy="baseline")
    dependencies = dict(protocol["inputs"])
    dependencies.update({str(p):sha(p) for p in list(HERE.glob("*.py"))+[out/"budget_schedule.csv", out/"factor_receipts.json"]})
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    save(out/"prepared.json", dict(cohort="recent", protocol_sha256=sha(HERE/"protocol.json"), source_and_input_hashes=dependencies, markets={"US":item}))
    print("PREPARED_MOMREV", summary, flush=True)


if __name__ == "__main__": main()
