"""Native statistical callbacks and diagnostics;no portfolio/account simulator."""

from pathlib import Path
import json
import traceback

import numpy as np
import pandas as pd
import sklearn

from common import HERE, read, save, sha
from prepare_features import panel
from src.quantlib.factor_learning import monthly_model_scores, matured_monthly_split
from src.quantlib.annual_forest import AnnualForest, array_digest
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def export_trees(model, path):
    arrays = {}
    for i, tree in enumerate(model.estimators_):
        for name in ["children_left", "children_right", "feature", "threshold", "value", "missing_go_to_left"]:
            arrays[str(i) + "_" + name] = getattr(tree.tree_, name)
    np.savez_compressed(path, **arrays)


def main():
    p = read(HERE / "protocol.json")
    cfg = p["model"]
    assert sklearn.__version__ == "1.9.1"
    source = HERE / "runtime/features"
    verification = read(source / "verification.json")
    for path, digest in verification["source_dependencies"].items():
        assert sha(path) == digest, path
    baseline = panel(source / "baseline.csv")
    labels = panel(source / "labels.csv")
    ends = pd.to_datetime(panel(source / "label_ends.csv").iloc[:, 0])
    dates = pd.DatetimeIndex(verification["evaluations"])
    out = HERE / "runtime/models"
    out.mkdir(exist_ok=False)
    inputs = {
        name: panel(source / (name + ".csv"))
        for name in verification["stock_features"] + verification["macro_features"]
    }
    kwargs = dict(
        evaluation_dates=dates,
        window=cfg["training_window_calendar_months"],
        validation_months=cfg["validation_months"],
        minimum_train_months=cfg["minimum_training_months"],
        rank_labels=False,
    )
    outputs, failures, receipts = {}, [], []
    for policy, names in [("forest_stock", verification["stock_features"]), ("forest_macro", list(inputs))]:
        folder = out / policy
        folder.mkdir()
        features = {name: inputs[name] for name in names}
        raw_names = [name for name in names if name in verification["macro_features"]]
        forest = AnnualForest(
            dates,
            feature_names=names,
            seed=cfg["seed"],
            n_estimators=cfg["n_estimators"],
            depths=cfg["depths"],
            feature_counts=cfg["feature_counts"],
            n_jobs=cfg["n_jobs_fit"],
        )

        def fit(x, y, v, z, live):
            result = forest(x, y, v, z, live)
            stamp = forest.predictions[-1]["decision"]
            anchor = forest.predictions[-1]["actual_fit_decision"]
            np.save(folder / (stamp + "_live.npy"), live, allow_pickle=False)
            np.save(folder / (stamp + "_prediction.npy"), result, allow_pickle=False)
            if stamp == anchor:
                export_trees(forest.model, folder / (anchor + "_trees.npz"))
            save(folder / "fits.json", forest.fits)
            save(folder / "predictions.json", forest.predictions)
            print("FOREST", policy, stamp, "fit", anchor, "range", float(np.ptp(result)), flush=True)
            return result

        try:
            result = monthly_model_scores(features, baseline, labels, ends, fit, unranked_features=raw_names, **kwargs)
        except Exception as exc:
            failure = dict(
                policy=policy,
                error=str(exc),
                traceback=traceback.format_exc(),
                outcome="REJECT_FROZEN_MODEL_UNKNOWN_ECONOMICS",
                no_fallback=True,
                completed_predictions=len(forest.predictions),
            )
            save(folder / "failure.json", failure)
            failures.append(failure)
            continue
        assert len(result["records"]) == 42 and all(r["fitted"] for r in result["records"])
        assert len(forest.fits) == 4
        scores = result["scores"]
        scores.to_csv(folder / "scores.csv")
        outputs[policy] = scores
        # Generic monthly records describe candidate datasets;actual annual
        # fit receipts,not within-year candidate splits,own training evidence.
        save(folder / "candidate_monthly_partitions.json", result["records"])
        annual = []
        for fit_row in forest.fits:
            split = matured_monthly_split(
                baseline.index,
                ends,
                pd.Timestamp(fit_row["fit_decision"]),
                window=cfg["training_window_calendar_months"],
                validation_months=cfg["validation_months"],
                minimum_train_months=cfg["minimum_training_months"],
            )
            annual.append(
                dict(
                    **fit_row,
                    train_months=[str(d.date()) for d in split.train],
                    valid_months=[str(d.date()) for d in split.valid],
                    latest_training_label_end=str(ends.loc[split.train].max().date()),
                    latest_validation_label_end=str(ends.loc[split.valid].max().date()),
                )
            )
        save(folder / "actual_annual_training_records.json", annual)
        # Verify admitted array fingerprints under future-label/feature
        # mutations and truncated history;this does not pretend to refit trees.
        pivot = dates[21]
        prefix = dates[dates <= pivot]
        changed_y = labels.copy()
        changed_y.loc[ends > pivot] *= -999
        changed_x = {k: v.copy() for k, v in features.items()}
        for frame in changed_x.values():
            frame.loc[frame.index > pivot] *= -777
        fingerprints = []

        def check(x, y, v, z, live):
            fingerprints.append(
                dict(
                    train_x_sha256=array_digest(x),
                    train_y_sha256=array_digest(y),
                    valid_x_sha256=array_digest(v),
                    valid_y_sha256=array_digest(z),
                    live_x_sha256=array_digest(live),
                )
            )
            return np.arange(len(live), dtype=float)  # diagnostic only,never strategy scores

        check_kwargs = {**kwargs, "evaluation_dates": prefix, "unranked_features": raw_names}
        monthly_model_scores(changed_x, baseline, changed_y, ends, check, **check_kwargs)
        altered = fingerprints.copy()
        fingerprints.clear()
        monthly_model_scores(
            {k: v.loc[:pivot] for k, v in features.items()},
            baseline.loc[:pivot],
            labels.loc[:pivot],
            ends.loc[:pivot],
            check,
            **check_kwargs,
        )
        assert fingerprints == altered
        actual_by_day = {r["fit_decision"]: r for r in annual}
        for day, fp in zip(prefix, altered, strict=True):
            stamp = day.date().isoformat()
            pred = next(r for r in forest.predictions if r["decision"] == stamp)
            assert fp["live_x_sha256"] == pred["live_x_sha256"]
            if stamp in actual_by_day:
                assert all(fp[k] == actual_by_day[stamp][k] for k in fp if k != "live_x_sha256")
        save(
            folder / "causal_array_verification.json",
            dict(
                future_and_truncated_array_fingerprints_exact=True,
                prefix_decisions=len(prefix),
                actual_fit_input_hashes_match=True,
                not_a_retrained_prediction_claim=True,
            ),
        )
    if "forest_macro" in outputs:
        ranks = {
            "baseline": baseline.reindex(dates).rank(axis=1, pct=True),
            "forest": outputs["forest_macro"].rank(axis=1, pct=True),
        }
        blend = combine_factors(ranks, method="explicit", weights={"baseline": 0.5, "forest": 0.5}, standardize=False)
        outputs["blend"] = blend.composite
        outputs["blend"].to_csv(out / "blend.csv")
        save(
            out / "combination.json",
            dict(method=blend.method, weights={"baseline": 0.5, "forest": 0.5}, standardize=False),
        )
    for split, index in [("all", dates), ("first_half", dates[:21]), ("second_half", dates[21:])]:
        folder = out / "diagnostics" / split
        folder.mkdir(parents=True)
        labels.reindex(index).to_csv(folder / "returns.csv")
        for name, values in {
            **{k: inputs[k] for k in verification["stock_features"]},
            "baseline": baseline,
            **outputs,
        }.items():
            values.reindex(index).where(labels.reindex(index).notna()).to_csv(folder / (name + ".csv"))
            response = json.loads(
                FactorAnalysisTool().execute(
                    factor_csv=str(folder / (name + ".csv")),
                    return_csv=str(folder / "returns.csv"),
                    output_dir=str(folder / name),
                    n_groups=5,
                )
            )
            receipts.append(dict(split=split, factor=name, result=response))
    save(out / "factor_receipts.json", receipts)
    save(
        HERE / "screen_summary.json",
        dict(
            completed_models=list(outputs),
            failed_models=failures,
            unique_stock_characteristics=12,
            macro_state_count=1,
            source_model_columns=25,
            not25independent_alphas=True,
            diagnostic_results=receipts,
            native_factor_analysis_calls=len(receipts),
            full_window_new_account_evidence=False,
            goal_complete=False,
        ),
    )
    print("FOREST_MODELS_COMPLETE", list(outputs), "failures", len(failures), flush=True)


if __name__ == "__main__":
    main()
