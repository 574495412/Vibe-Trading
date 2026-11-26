"""Independent saved-tree traversal, maturity and native FA arithmetic."""
import hashlib
import json
from pathlib import Path
import zlib

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def independent_tree_prediction(document, x):
    learner = document["learner"]
    assert learner["objective"]["name"] == "reg:squarederror"
    assert learner["gradient_booster"]["name"] == "gbtree"
    model = learner["gradient_booster"]["model"]
    assert set(model["tree_info"]) == {0}
    base = float(learner["learner_model_param"]["base_score"])
    assert base == .5
    values = np.asarray(x, dtype=np.float32)
    total = np.full(len(values), base, dtype=np.float32)
    for tree in model["trees"]:
        assert not any(tree["split_type"])
        left = np.asarray(tree["left_children"], dtype=int)
        right = np.asarray(tree["right_children"], dtype=int)
        feature = np.asarray(tree["split_indices"], dtype=int)
        threshold = np.asarray(tree["split_conditions"], dtype=np.float32)
        default_left = np.asarray(tree["default_left"], dtype=bool)
        node = np.zeros(len(values), dtype=int)
        for _ in range(10):
            active = np.flatnonzero(left[node] >= 0)
            if not len(active):
                break
            current = node[active]
            cell = values[active, feature[current]]
            take_left = np.where(np.isnan(cell), default_left[current], cell < threshold[current])
            node[active] = np.where(take_left, left[current], right[current])
        assert (left[node] < 0).all()
        total = np.asarray(total + threshold[node], dtype=np.float32)
    return total, len(model["trees"])


def main():
    result = read(HERE / "results.json")
    assert result["actual_primary_statistical_models"] == 42
    out = HERE / "runtime/models"
    fits = read(out / "fit_records.json")
    partitions = read(out / "training_partitions.json")
    assert len(fits) == len(partitions) == 42
    predictions_checked, maximum_error, trees_checked = 0, 0., 0
    for row, split in zip(fits, partitions, strict=True):
        assert split["decision"] == row["decision"] and split["fitted"]
        decision = pd.Timestamp(row["decision"])
        assert pd.Timestamp(split["latest_training_label_end"]) <= pd.Timestamp(split["validation_months"][0])
        assert pd.Timestamp(split["latest_validation_label_end"]) <= decision
        assert set(split["train_months"]).isdisjoint(split["validation_months"])
        assert len(split["validation_months"]) == 6 and len(split["train_months"]) >= 12
        path = Path(row["model_path"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["model_sha256"]
        raw = zlib.decompress(path.read_bytes())
        assert hashlib.sha256(raw).hexdigest() == row["model_raw_sha256"]
        document = json.loads(raw)
        data = np.load(out / (row["decision"] + ".live.npz"), allow_pickle=False)
        independent, ntrees = independent_tree_prediction(document, data["values"])
        observed = data["prediction"]
        error = float(np.max(np.abs(independent - observed)))
        assert error < 1e-5, (row["decision"], error)
        assert ntrees == row["actual_boosted_rounds"]
        assert row["prediction_uses_all_saved_trees"] and row["unused_source_yaml_n_estimators"] == 647
        predictions_checked += len(observed)
        trees_checked += ntrees
        maximum_error = max(maximum_error, error)
    groups_checked, group_error, stats = 0, 0., []
    for split in ["all", "first_half", "second_half"]:
        for name in ["model", "same_mask_baseline"]:
            folder = out / "diagnostics" / split / name
            factor = pd.read_csv(folder / "factor.csv", index_col=0)
            labels = pd.read_csv(folder / "returns.csv", index_col=0)
            equity = pd.read_csv(folder / "analysis/group_equity.csv", index_col=0)
            running, ics = np.ones(5), []
            for day in equity.index:
                paired = pd.DataFrame(dict(f=factor.loc[day], r=labels.loc[day])).dropna()
                ordered = paired.sort_values("f", kind="stable")
                edges = np.linspace(1, len(ordered), 6)[1:]
                bins = np.searchsorted(edges, np.arange(1, len(ordered)+1), side="left")
                for g in range(5):
                    v = ordered.r.to_numpy()[bins == g]
                    running[g] *= 1 + sum(float(x) for x in v)/len(v)
                    error = abs(running[g] - equity.at[day, f"Group_{g+1}"])
                    assert error < 1e-12
                    group_error = max(group_error, error)
                    groups_checked += 1
                ics.append(float(spearmanr(paired.f,paired.r).statistic))
            expected = dict(ic_mean=float(np.mean(ics)), ic_std=float(np.std(ics,ddof=1)), ir=float(np.mean(ics)/np.std(ics,ddof=1)), ic_positive_ratio=float(np.mean(np.array(ics)>0)))
            actual = read(folder / "analysis/ic_summary.json")
            for key,value in expected.items():
                assert abs(value-actual[key]) < .000051, (split,name,key)
            stats.append(dict(split=split,score=name,independent=expected,reported=actual))
    assert groups_checked == 840
    save(HERE / "independent_statistics_verification.json", dict(
        actual_saved_models_read=42, primary_prediction_cells_traversed=predictions_checked,
        actual_saved_trees_traversed=trees_checked, max_absolute_independent_tree_prediction_error=maximum_error,
        source_all_tree_inference_verified=True, source_unused_n_estimators_not_misreported=True,
        actual_native_fold_maturity_partitions_checked=42, actual_native_group_NAV_points_checked=groups_checked,
        max_group_NAV_error=group_error, independent_IC_checks=stats,
        no_portfolio_or_funded_return_simulator_used=True, goal_complete=False,
    ))
    print("INDEPENDENT_XGBOOST_STATISTICS",predictions_checked,"predictions;",trees_checked,"trees;840nativegroupNAVpoints")


if __name__ == "__main__":
    main()
