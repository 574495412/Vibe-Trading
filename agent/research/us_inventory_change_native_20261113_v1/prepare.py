"""Cached native annual inputs, Registry and actual predictive diagnostics."""
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd

from backtest.loaders.sec_inventory import index_inventory_facts, admit_annual_inventory
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def main():
    protocol, freeze = read(HERE / "protocol.json"), read(HERE / "implementation_freeze.json")
    for path, digest in {**protocol["inputs"], **freeze["hashes"]}.items():
        assert sha(path) == digest, path
    out = HERE / "runtime"
    if shutil.disk_usage(HERE).free < 1024 ** 3:
        raise RuntimeError("Input preparation requires1GiB free; retain existing evidence")
    out.mkdir(exist_ok=False)
    snapshots = out / "snapshots"
    snapshots.mkdir()
    baseline = pd.read_csv(protocol["baseline"], index_col=0, parse_dates=True, float_precision="round_trip")
    dates, codes = baseline.index, baseline.columns
    assert len(dates) == 42 and len(codes) == 495
    clocks = read(protocol["snapshot_clocks"])
    members = read(protocol["issuer_plan"])["issuer_members"]
    fields = dict(annual_inventory="inventory", previous_annual_inventory="previous_inventory", annual_assets="assets", previous_annual_assets="previous_assets")
    inputs = {"fund:" + name: pd.DataFrame(np.nan, index=dates, columns=codes) for name in fields}
    counts, dependencies, records, known, future_checks = Counter(), {}, 0, 0, 0
    for number, (cik, names) in enumerate(sorted(members.items()), 1):
        stocks = [s + ".US" for s in names if s + ".US" in codes]
        if not stocks:
            continue
        file = Path(protocol["financial_source_root"]) / (cik + ".json")
        source = read(file)
        dependencies[str(file)] = sha(file)
        for path, digest in source["sources"].items():
            assert sha(path) == digest, path
            dependencies[path] = digest
        fact_paths = [p for p in source["sources"] if p.endswith("/companyfacts.json")]
        assert len(fact_paths) == 1
        index = index_inventory_facts(read(fact_paths[0]))
        issuer_records, issuer_proofs = [], {}
        for day in dates:
            label = str(day.date())
            state = source["states"].get(label, {})
            annual = source["annual_records"].get(state.get("accession")) if state.get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED" else None
            value = admit_annual_inventory(annual, index, asof=clocks[label]["asof"], max_age_days=550)
            proof = hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()
            issuer_proofs[proof] = value
            issuer_records.append(dict(decision=label, symbols=stocks, selected_state=state, proof_sha256=proof))
            counts[value["reason"]] += 1
            records += 1
            if value["status"] == "KNOWN_FIELDS":
                known += 1
                for name, field in fields.items():
                    for symbol in stocks:
                        inputs["fund:" + name].at[day, symbol] = float(value["fields"][field]["value"])
        # Remove all future-filed rows at a real middle decision and perturb
        # them separately. Both native source payloads must remain identical.
        pivot = dates[21]
        label = str(pivot.date())
        state = source["states"].get(label, {})
        annual = source["annual_records"].get(state.get("accession")) if state.get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED" else None
        original = admit_annual_inventory(annual, index, asof=clocks[label]["asof"])
        truncated = {key: [r for r in rows if r.get("filed", "9999") <= label] for key, rows in index.items()}
        perturbed = {key: [dict(r, val=999999999999999) if r.get("filed", "9999") > label else r for r in rows] for key, rows in index.items()}
        assert admit_annual_inventory(annual, truncated, asof=clocks[label]["asof"]) == original
        assert admit_annual_inventory(annual, perturbed, asof=clocks[label]["asof"]) == original
        future_checks += 1
        save(snapshots / (cik + ".json"), dict(states=issuer_records, proofs=issuer_proofs))
        if shutil.disk_usage(HERE).free < 1024 ** 3 or sum(p.stat().st_size for p in snapshots.glob("*.json")) > 128 * 1024 ** 2:
            raise RuntimeError("Bounded input-storage budget reached; preserve partial sources,no diagnostics")
        if number % 100 == 0:
            print("INVENTORY_INPUT_ISSUERS", number, flush=True)
    for name, frame in inputs.items():
        frame.to_csv(out / (name.replace(":", "_") + ".csv"))
    registry = Registry()
    raw = registry.compute(protocol["factor_id"], inputs).where(baseline.notna())
    raw.to_csv(out / "raw_inventory_change.csv")
    asset_growth = (inputs["fund:annual_assets"] - inputs["fund:previous_annual_assets"]) / inputs["fund:previous_annual_assets"]
    old_asset_factor = registry.compute("fund_asset_growth", {"fund:asset_growth": asset_growth}).where(baseline.notna())
    old_asset_factor.to_csv(out / "existing_asset_growth.csv")
    scalar_checks = 0
    for file in snapshots.glob("*.json"):
        issuer = read(file)
        for record in issuer["states"]:
            row = issuer["proofs"][record["proof_sha256"]]
            assert hashlib.sha256(json.dumps(row, sort_keys=True, allow_nan=False).encode()).hexdigest() == record["proof_sha256"]
            if row["status"] != "KNOWN_FIELDS":
                continue
            f = {k: Decimal(v["value"]) for k, v in row["fields"].items()}
            expected = -(f["inventory"] - f["previous_inventory"]) / ((f["assets"] + f["previous_assets"]) / 2)
            day = pd.Timestamp(record["decision"])
            for symbol in record["symbols"]:
                actual = raw.at[day, symbol]
                if pd.notna(baseline.at[day, symbol]):
                    assert abs(float(expected) - actual) < 1e-12
                    scalar_checks += 1
    compared, skipped = [], []
    peer_inputs = [(str(out / "existing_asset_growth.csv"), old_asset_factor), (protocol["baseline"], baseline)]
    for name in freeze["peer_files"]:
        values = pd.read_csv(name, index_col=0, float_precision="round_trip")
        try:
            values.index = pd.to_datetime(values.index)
        except (ValueError, TypeError):
            skipped.append(dict(path=name, reason="non_datetime_index"))
            continue
        if not values.index.is_unique:
            skipped.append(dict(path=name, reason="duplicate_index"))
            continue
        peer_inputs.append((name, values.reindex(index=dates, columns=codes).apply(pd.to_numeric, errors="coerce")))
    for name, values in peer_inputs:
        shared = (raw.notna() & values.notna()).sum(axis=1)
        correlations = raw.corrwith(values, axis=1, method="pearson").where(shared >= 30).dropna()
        if len(correlations) < 20:
            skipped.append(dict(path=name, reason="fewer_than20shared_dates"))
            continue
        compared.append(dict(path=name, dates=len(correlations), mean_abs_pearson=float(correlations.abs().mean())))
    compared.sort(key=lambda row: -row["mean_abs_pearson"])
    duplicate = any(row["mean_abs_pearson"] > .99 for row in compared)
    save(out / "deduplication.json", dict(compared=compared, skipped=skipped, duplicate=duplicate, completed_before_any_account=True, all_registered_factors_not_claimed=True))
    save(out / "source_dependencies.json", dependencies)
    verification = dict(issuer_months=records, known_issuer_months=known, known_eligible_scalar_factor_checks=scalar_checks,
                        actual_issuer_future_row_perturbation_and_truncation_checks=future_checks, reason_counts=dict(counts),
                        known_by_decision={str(d.date()): int(raw.loc[d].notna().sum()) for d in dates},
                        finite_factor_cells=int(raw.notna().to_numpy().sum()), shared_support_duplicate=duplicate,
                        peer_panels_compared=len(compared), source_historical_first_seen_certified=False,
                        original_source_monthly_lag_reproduced=False)
    save(HERE / "input_verification.json", verification)
    save(HERE / "registry_metadata.json", registry.get(protocol["factor_id"]).meta)
    if min(verification["known_by_decision"].values()) < 50:
        save(HERE / "screen_results.json", dict(stage="input_coverage_rejected", actual_factor_analysis_calls=0, native_accounts=0, actual_initial_benches=0, goal_complete=False))
        print("INPUT_COVERAGE_REJECTED", flush=True)
        return
    labels = pd.read_csv(protocol["labels"], index_col=0, parse_dates=True, float_precision="round_trip")
    assert labels.index.equals(dates) and labels.columns.equals(codes)
    receipts = []
    for split, subset in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / split
        folder.mkdir()
        raw.loc[subset].where(labels.loc[subset].notna()).to_csv(folder / "factor.csv")
        labels.loc[subset].to_csv(folder / "returns.csv")
        response = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder / "factor.csv"), return_csv=str(folder / "returns.csv"), output_dir=str(folder / "analysis"), n_groups=5))
        receipts.append(dict(split=split, result=response))
        save(out / "factor_receipts.json", receipts)
        assert response["status"] == "ok", response
    stats = read(out / "all/analysis/ic_summary.json")
    passed = stats["ic_mean"] > .03 and stats["ir"] > .5 and stats["ic_positive_ratio"] > .55 and not duplicate
    save(HERE / "screen_results.json", dict(stage="predictive_pass" if passed else "predictive_or_duplicate_rejected", raw_ic_summary=stats,
         actual_factor_analysis_calls=3, predictive_and_dedup_passed=passed, shared_support_duplicate=duplicate,
         native_accounts=0, actual_initial_benches=0, goal_complete=False))
    print("NATIVE_INVENTORY_SCREEN", stats, "passed", passed, "duplicate", duplicate, flush=True)


if __name__ == "__main__":
    main()
