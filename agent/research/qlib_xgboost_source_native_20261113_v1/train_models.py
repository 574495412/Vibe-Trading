"""Native matured-label callbacks, immutable statistical models and FA."""
import hashlib
import json
from pathlib import Path
import shutil
import traceback
import zlib

import numpy as np
import pandas as pd

from src.quantlib.factor_learning import monthly_model_scores
from src.quantlib.source_xgboost import SourceXGBoost, source_zscore_labels
from src.quantlib.annual_forest import array_digest
from src.tools.factor_analysis_tool import FactorAnalysisTool

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def load(p):
    return pd.read_csv(p, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol, frozen = read(HERE / "protocol.json"), read(HERE / "prediction_freeze.json")
    for p, digest in frozen["hashes"].items():
        assert sha(p) == digest, p
    receipt = read(HERE / "feature_preparation_receipt.json")
    for p, digest in receipt["outputs"].items():
        assert sha(p) == digest, p
    source = HERE / "runtime/features"
    metadata = read(source / "metadata.json")
    baseline, labels = load(source / "baseline.csv"), load(source / "labels.csv")
    ends = pd.to_datetime(load(source / "label_ends.csv").iloc[:, 0])
    archive = np.load(source / "features.npz", allow_pickle=False)
    features = {name:pd.DataFrame(archive[name], index=baseline.index, columns=baseline.columns) for name in metadata["feature_names"]}
    dates = pd.DatetimeIndex(metadata["evaluations"])
    target = source_zscore_labels(labels, baseline.notna())
    out = HERE / "runtime/models"
    out.mkdir(exist_ok=False)
    target.to_csv(out / "normalized_labels.csv")
    backend = SourceXGBoost(list(features))
    assert backend.params == protocol["model"]["parameters"]
    count, records, predictions = [0], [], {}
    kwargs = dict(evaluation_dates=dates, window=24, validation_months=6, minimum_train_months=12,
                  minimum_rows=100, unranked_features=list(features), rank_labels=False)

    def callback(x,y,v,z,live):
        if shutil.disk_usage(HERE).free < 1024**3 or sum(p.stat().st_size for p in HERE.rglob("*") if p.is_file()) > 512*1024**2:
            raise RuntimeError("Frozen disk budget reached;preserve models without economics")
        day = dates[count[0]]
        predicted = backend(x,y,v,z,live)
        stamp = str(day.date())
        raw = backend.model.save_raw(raw_format="json")
        file = out / (stamp + ".model.json.z")
        file.write_bytes(zlib.compress(raw, level=9))
        np.savez_compressed(out / (stamp + ".live.npz"), values=live, prediction=predicted)
        row = dict(decision=stamp, model_path=str(file), model_sha256=sha(file), model_raw_sha256=hashlib.sha256(raw).hexdigest(),
                   prediction_range=float(np.ptp(predicted)), **backend.last_record)
        records.append(row)
        save(out / "fit_records.json", records)
        predictions[day] = predicted.copy()
        count[0] += 1
        print("XGBOOST_NATIVE", stamp, "rounds", row["actual_boosted_rounds"], "best", row["best_iteration"], "range", row["prediction_range"], flush=True)
        return predicted

    try:
        result = monthly_model_scores(features, baseline, target, ends, callback, **kwargs)
        assert len(records) == 42 and all(r["fitted"] for r in result["records"])
        scores = result["scores"]
        scores.to_csv(out / "scores.csv")
        save(out / "training_partitions.json", result["records"])
        # Audit actual native dataset construction under future changes and
        # truncation. Equal data hashes plus3independent real model replays
        # cover all42primary fits without calling audits new candidates.
        by_day = {pd.Timestamp(r["decision"]):r for r in records}
        audited = 0
        anchors = [dates[0], dates[21], dates[-1]]
        replay_inputs = {}
        for anchor in anchors:
            subset = dates[dates <= anchor]
            changed = {k:f.copy() for k,f in features.items()}
            for f in changed.values():
                f.loc[f.index > anchor] *= -17
            altered_labels = labels.copy()
            altered_labels.loc[ends > anchor] *= -13
            altered_target = source_zscore_labels(altered_labels, baseline.notna())
            for mode in ["future_perturbation", "truncated_history"]:
                calls = [0]
                def check(x,y,v,z,live):
                    nonlocal audited
                    day = subset[calls[0]]
                    calls[0] += 1
                    row = by_day[day]
                    for key, value in [("train_x",x),("train_y",y),("valid_x",v),("valid_y",z),("live_x",live)]:
                        assert array_digest(value) == row[key + "_sha256"], (day, mode, key)
                    audited += 1
                    if day == anchor:
                        replay_inputs[day] = (x.copy(),y.copy(),v.copy(),z.copy(),live.copy())
                    return predictions[day]
                if mode == "future_perturbation":
                    checked = monthly_model_scores(changed, baseline, altered_target, ends, check, **{**kwargs,"evaluation_dates":subset})
                else:
                    short_labels = altered_labels.loc[:anchor].copy()
                    short_labels.loc[ends.loc[:anchor] > anchor] = np.nan
                    short_target = source_zscore_labels(short_labels, baseline.loc[:anchor].notna())
                    checked = monthly_model_scores({k:f.loc[:anchor] for k,f in features.items()}, baseline.loc[:anchor], short_target, ends.loc[:anchor], check, **{**kwargs,"evaluation_dates":subset})
                pd.testing.assert_frame_equal(checked["scores"], scores.loc[subset], check_exact=True)
        assert audited == 130
        replay = []
        for day in anchors:
            model = SourceXGBoost(list(features))
            predicted = model(*replay_inputs[day])
            np.testing.assert_array_equal(predicted, predictions[day])
            replay.append(dict(decision=str(day.date()), exact_primary_predictions=True, **model.last_record))
        save(out / "causal_dataset_and_replay_verification.json", dict(
            native_fold_constructions_with_equal_data_hashes=audited, primary_models_covered=42,
            actual_independent_statistical_refits=3, replays=replay,
            no_new_candidates_or_accounts=True, future_maturity_and_truncation_prefix_exact=True))
        dedup = []
        comparisons = [("frozen_baseline",baseline.reindex(dates))]
        comparisons += [("model_input:" + name,f.reindex(dates)) for name,f in features.items()]
        for filename in frozen["peer_files"]:
            f = load(filename)
            if f.index.is_unique:
                comparisons.append((filename,f.reindex(index=dates,columns=baseline.columns)))
        for name,f in comparisons:
            shared = (scores.notna() & f.notna()).sum(axis=1)
            corr = scores.corrwith(f,axis=1,method="pearson").where(shared >= 30).dropna()
            if len(corr) >= 20:
                dedup.append(dict(name=name, matched_dates=len(corr), mean_abs_pearson=float(corr.abs().mean())))
        dedup.sort(key=lambda r:-r["mean_abs_pearson"])
        duplicate = any(r["mean_abs_pearson"] > .99 for r in dedup)
        save(out / "deduplication.json", dict(compared=dedup, duplicate=duplicate, before_account_dispatch=True, all_registered_definitions_not_claimed=True))
        receipts = []
        for split,subset in [("all",dates),("first_half",dates[:21]),("second_half",dates[21:])]:
            for name,frame in [("model",scores),("same_mask_baseline",baseline.reindex(dates).where(scores.notna()))]:
                folder = out / "diagnostics" / split / name
                folder.mkdir(parents=True)
                frame.loc[subset].where(labels.loc[subset].notna()).to_csv(folder / "factor.csv")
                labels.loc[subset].to_csv(folder / "returns.csv")
                response = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder / "factor.csv"),return_csv=str(folder / "returns.csv"),output_dir=str(folder / "analysis"),n_groups=5))
                receipts.append(dict(split=split,score=name,result=response))
                save(out / "factor_receipts.json",receipts)
                assert response["status"] == "ok", response
        stats = read(out / "diagnostics/all/model/analysis/ic_summary.json")
        passed = stats["ic_mean"] > .03 and stats["ir"] > .5 and stats["ic_positive_ratio"] > .55 and not duplicate
        save(HERE / "results.json", dict(
            status="predictive_admission_passed_accounts_pending" if passed else "predictive_or_duplicate_rejected",
            actual_primary_statistical_models=42, additional_real_refits_for_verification=3,
            actual_native_factor_analysis_calls=6, model_IC_summary=stats,
            predictive_and_dedup_passed=passed, duplicate=duplicate,
            native_account_attempts=0, actual_initial_benches=0, goal_complete=False,
            independent_oos=False, original_LightGBM_failure_preserved=True,
        ))
        print("XGBOOST_PREDICTIVE_ADMISSION",stats,"passed",passed,"duplicate",duplicate,flush=True)
    except Exception as error:
        save(out / "failure.json",dict(error=str(error),traceback=traceback.format_exc(),completed_primary_fits=len(records),
             outcome="REJECT_FROZEN_MODEL_OR_ENGINEERING_STAGE;UNKNOWN_FULL_ECONOMICS",no_retuning_or_outcome_fallback=True,
             native_accounts=0,actual_initial_benches=0,goal_complete=False))
        raise


if __name__ == "__main__":
    main()
