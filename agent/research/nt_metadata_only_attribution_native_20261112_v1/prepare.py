"""Remove NT event values, preserving the original known mask and blend contract."""

from copy import deepcopy
import csv
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from common import HERE, read, save, sha
from src.quantlib.combination import combine_factors


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    p = read(HERE / "protocol.json")
    for path, digest in p["inputs"].items():
        assert sha(path) == digest, path
    old = read(p["parent_prepared"])
    item = deepcopy(old["markets"]["US"])
    root = Path(p["parent_prepared"]).parent
    raw = panel(p["nt_score_source"])
    baseline = panel(root / "baseline.csv")
    coverage = pd.DataFrame(False, index=raw.index, columns=raw.columns)
    for row in read(p["metadata_snapshot_source"]):
        for symbol in row["symbols"]:
            coverage.at[pd.Timestamp(row["decision"]), symbol] = row["coverage_complete"]
    known = coverage & baseline.notna()
    original_known = raw.notna()
    assert int((known != original_known).sum().sum()) == 14
    assert not (original_known & ~known).any().any()
    neutral = pd.DataFrame(0.0, index=raw.index, columns=raw.columns).where(known)
    rank = baseline.rank(axis=1, pct=True)
    score = combine_factors(
        {"baseline": rank, "nt": neutral.rank(axis=1, pct=True)},
        method="explicit",
        weights={"baseline": 0.75, "nt": 0.25},
        standardize=False,
    ).composite
    score = score.where(known, rank).where(baseline.notna())
    assert score.notna().equals(baseline.notna()) and neutral.notna().equals(known)
    out = HERE / "runtime/inputs_recent"
    out.mkdir(parents=True, exist_ok=False)
    neutral.to_csv(out / "neutral_on_same_mask.csv")
    score.to_csv(out / "coverage_only.csv")
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    entries = []
    field = "score_monthly_coverage_only"
    for source in bridge["sources"]:
        assert sha(source["path"]) == item["input_hashes"][source["path"]]
        dest = out / (source["symbol"] + ".csv")
        with open(source["path"], newline="") as a, dest.open("w", newline="") as b:
            reader = csv.DictReader(a)
            assert field not in reader.fieldnames
            writer = csv.DictWriter(b, fieldnames=reader.fieldnames + [field])
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                value = score.at[day, source["symbol"]] if day in score.index and source["symbol"] in score else np.nan
                row[field] = repr(float(value)) if pd.notna(value) else ""
                writer.writerow(row)
        with open(source["path"], newline="") as a, dest.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == v for k, v in before.items())
        entry = deepcopy(source)
        entry["path"] = str(dest)
        entry["columns"][field] = field
        entries.append(entry)
    target = out / "data_bridge.yaml"
    target.write_text(yaml.safe_dump({"sources": entries}, sort_keys=False))
    (out / "base_config.json").write_bytes(Path(item["base_config"]).read_bytes())
    budget = pd.read_csv(item["budget_path"], float_precision="round_trip")
    budget["coverage_only"] = budget.adaptive
    budget.to_csv(out / "budget_schedule.csv", index=False)
    save(out / "factor_receipts.json", [])
    item.update(
        bridge=str(target),
        bridge_sha256=sha(target),
        base_config=str(out / "base_config.json"),
        base_config_sha256=sha(out / "base_config.json"),
        budget_path=str(out / "budget_schedule.csv"),
        budget_sha256=sha(out / "budget_schedule.csv"),
        input_hashes={e["path"]: sha(e["path"]) for e in entries},
    )
    deps = dict(p["inputs"])
    deps.update(
        {
            str(f): sha(f)
            for f in list(HERE.glob("*.py"))
            + [out / "neutral_on_same_mask.csv", out / "coverage_only.csv", out / "budget_schedule.csv"]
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
    save(
        HERE / "preflight.json",
        dict(
            post_result_diagnostic=True,
            known_mask_uses_metadata_only=True,
            changed_original_mask_cells=14,
            eligibility_and_budget_exact=True,
            new_factors=0,
            new_factor_analysis_calls=0,
            new_alpha_claim=False,
            goal_complete=False,
        ),
    )
    print("PREPARED_COVERAGE_ONLY_ABLATION", flush=True)


if __name__ == "__main__":
    main()
