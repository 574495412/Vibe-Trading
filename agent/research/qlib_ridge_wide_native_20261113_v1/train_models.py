"""Source wide Ridge via native monthly learning callbacks;no NAV engine."""
import hashlib
import json
from pathlib import Path
import shutil
import traceback

import numpy as np
import pandas as pd

from src.quantlib.factor_learning import matured_monthly_split, monthly_model_scores
from src.quantlib.source_wide_ridge import SourceWideRidge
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
    return pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip")


def norm_rows(features, baseline, ends, day):
    split = matured_monthly_split(baseline.index,ends,day,window=24,validation_months=6,minimum_train_months=12)
    assert split is not None
    raw = np.column_stack([f.reindex(split.train).to_numpy().ravel() for f in features.values()])
    return raw, split


def main():
    protocol, frozen = read(HERE / "protocol.json"), read(HERE / "implementation_freeze.json")
    for name,digest in {**protocol["inputs"],**frozen["hashes"]}.items():
        assert sha(name) == digest,name
    source = Path(protocol["parent_feature_bundle"])
    meta = read(source / "metadata.json")
    baseline,labels = load(source / "baseline.csv"),load(source / "labels.csv")
    ends = pd.to_datetime(load(source / "label_ends.csv").iloc[:,0])
    bundle = np.load(source / "features.npz",allow_pickle=False)
    features = {name:pd.DataFrame(bundle[name],index=baseline.index,columns=baseline.columns) for name in meta["feature_names"]}
    dates = pd.DatetimeIndex(meta["evaluations"])
    assert len(dates) == 42 and len(features) == 158
    out = HERE / "runtime/models"
    out.mkdir(parents=True,exist_ok=False)
    kwargs = dict(evaluation_dates=dates,window=24,validation_months=6,minimum_train_months=12,minimum_rows=100,
                  unranked_features=list(features),rank_labels=True)
    records,predictions,count = [],{},[0]
    def callback(x,y,v,z,live):
        if shutil.disk_usage(HERE).free < 1024**3:
            raise RuntimeError("Need1GiB free;preserve partial models without economics")
        day = dates[count[0]]
        normalization,split = norm_rows(features,baseline,ends,day)
        model = SourceWideRidge(normalization,list(features))
        predicted = model(x,y,v,z,live)
        stamp = str(day.date())
        file = out / (stamp + ".weights.npz")
        np.savez_compressed(file,median=model.median,scale=model.scale,coefficients=model.model.coef_)
        np.save(out / (stamp + ".prediction.npy"),predicted,allow_pickle=False)
        row = dict(decision=stamp,normalization_months=[str(d.date()) for d in split.train],
                   model_path=str(file),model_sha256=sha(file),prediction_range=float(np.ptp(predicted)),**model.last_record)
        records.append(row)
        save(out / "fit_records.json",records)
        predictions[day] = predicted.copy()
        count[0] += 1
        print("WIDE_RIDGE",stamp,"range",row["prediction_range"],flush=True)
        return predicted
    try:
        result = monthly_model_scores(features,baseline,labels,ends,callback,**kwargs)
        assert len(records) == 42 and all(r["fitted"] for r in result["records"])
        scores = result["scores"]
        scores.to_csv(out / "scores.csv")
        save(out / "training_partitions.json",result["records"])
        old_models = source.parent / "models"
        pd.testing.assert_frame_equal(scores.notna(),load(old_models / "scores.csv").notna(),check_exact=True)
        by_day = {pd.Timestamp(r["decision"]):r for r in records}
        anchors,audits,replay_inputs = [dates[0],dates[21],dates[-1]],0,{}
        for anchor in anchors:
            subset = dates[dates <= anchor]
            changed = {k:f.copy() for k,f in features.items()}
            for f in changed.values():
                f.loc[f.index > anchor] *= -17
            altered_y = labels.copy()
            altered_y.loc[ends > anchor] *= -13
            for mode in ["future","truncated"]:
                active_features = changed if mode == "future" else {k:f.loc[:anchor] for k,f in features.items()}
                active_base = baseline if mode == "future" else baseline.loc[:anchor]
                active_ends = ends if mode == "future" else ends.loc[:anchor]
                active_labels = altered_y if mode == "future" else altered_y.loc[:anchor].copy()
                if mode == "truncated":
                    active_labels.loc[active_ends > anchor] = np.nan
                calls = [0]
                def check(x,y,v,z,live):
                    nonlocal audits
                    day = subset[calls[0]]
                    calls[0] += 1
                    row = by_day[day]
                    normalization,sp = norm_rows(active_features,active_base,active_ends,day)
                    assert array_digest(normalization) == row["normalization_x_sha256"]
                    assert [str(d.date()) for d in sp.train] == row["normalization_months"]
                    for name,data in [("train_x",x),("train_y",y),("valid_x",v),("valid_y",z),("live_x",live)]:
                        assert array_digest(data) == row[name + "_sha256"],(day,mode,name)
                    audits += 1
                    if day == anchor:
                        replay_inputs[day] = (normalization.copy(),[a.copy() for a in [x,y,v,z,live]])
                    return predictions[day]
                audited = monthly_model_scores(active_features,active_base,active_labels,active_ends,check,**{**kwargs,"evaluation_dates":subset})
                pd.testing.assert_frame_equal(audited["scores"],scores.loc[subset],check_exact=True)
        assert audits == 130
        replays = []
        for day,(normalization,args) in replay_inputs.items():
            model = SourceWideRidge(normalization,list(features))
            np.testing.assert_array_equal(model(*args),predictions[day])
            replays.append(dict(decision=str(day.date()),exact_primary_prediction=True,**model.last_record))
        save(out / "causal_verification.json",dict(dataset_and_normalizer_constructions=audits,primary_models_covered=42,actual_independent_refits=3,replays=replays))
        candidates = [("frozen_baseline",baseline.reindex(dates))] + [("input:"+name,f.reindex(dates)) for name,f in features.items()]
        for filename in frozen["peer_files"]:
            f = load(filename)
            if f.index.is_unique:
                candidates.append((filename,f.reindex(index=dates,columns=baseline.columns)))
        peers = []
        for name,f in candidates:
            shared = (scores.notna() & f.notna()).sum(axis=1)
            corr = scores.corrwith(f,axis=1,method="pearson").where(shared>=30).dropna()
            if len(corr)>=20:
                peers.append(dict(name=name,dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
        peers.sort(key=lambda x:-x["mean_abs_pearson"])
        duplicate = any(row["mean_abs_pearson"]>.99 for row in peers)
        save(out / "deduplication.json",dict(compared=peers,duplicate=duplicate,before_accounts=True,all_registered_factors_not_claimed=True))
        receipts,reused = [],[]
        for split,subset in [("all",dates),("first_half",dates[:21]),("second_half",dates[21:])]:
            folder = out / "diagnostics" / split
            folder.mkdir(parents=True)
            scores.loc[subset].where(labels.loc[subset].notna()).to_csv(folder / "factor.csv")
            labels.loc[subset].to_csv(folder / "returns.csv")
            response = json.loads(FactorAnalysisTool().execute(factor_csv=str(folder / "factor.csv"),return_csv=str(folder / "returns.csv"),output_dir=str(folder / "analysis"),n_groups=5))
            receipts.append(dict(split=split,score="wide_ridge",result=response))
            save(out / "factor_receipts.json",receipts)
            assert response["status"] == "ok",response
            control = old_models / "diagnostics" / split / "same_mask_baseline"
            expected = baseline.loc[subset].where(scores.loc[subset].notna() & labels.loc[subset].notna())
            pd.testing.assert_frame_equal(load(control / "factor.csv"),expected,check_exact=True)
            pd.testing.assert_frame_equal(load(control / "returns.csv"),labels.loc[subset],check_exact=True)
            reused.append(dict(split=split,control=str(control),same_input_values_exact=True,new_factor_analysis_calls=0))
        save(out / "reused_baseline_diagnostics.json",reused)
        stats = read(out / "diagnostics/all/analysis/ic_summary.json")
        passed = stats["ic_mean"]>.03 and stats["ir"]>.5 and stats["ic_positive_ratio"]>.55 and not duplicate
        save(HERE / "results.json",dict(status="predictive_pass_accounts_pending" if passed else "predictive_or_duplicate_rejected",
             actual_primary_models=42,additional_independent_refits=3,actual_new_native_factor_analysis_calls=3,
             reused_same_input_baseline_diagnostics=3,model_IC_summary=stats,predictive_and_dedup_passed=passed,duplicate=duplicate,
             combinations_computed=0,native_account_attempts=0,actual_initial_benches=0,goal_complete=False,independent_oos=False))
        print("WIDE_RIDGE_PREDICTIVE_ADMISSION",stats,"passed",passed,"duplicate",duplicate,flush=True)
    except Exception as exc:
        save(out / "failure.json",dict(error=str(exc),traceback=traceback.format_exc(),primary_fits_completed=len(records),
             no_retuning_or_fit_failure_fallback=True,full_economics="UNKNOWN",native_accounts=0,actual_initial_benches=0,goal_complete=False))
        raise


if __name__ == "__main__":
    main()
