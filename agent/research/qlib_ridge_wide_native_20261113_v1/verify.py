"""Independent source normalization, augmented-SVD coefficients and FA math."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import lstsq
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def save(p,value):
    Path(p).write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def load(p):
    return pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    protocol = read(HERE / "protocol.json")
    source = Path(protocol["parent_feature_bundle"])
    meta = read(source / "metadata.json")
    baseline,labels = load(source / "baseline.csv"),load(source / "labels.csv")
    ends = pd.to_datetime(load(source / "label_ends.csv").iloc[:,0])
    archive = np.load(source / "features.npz",allow_pickle=False)
    raw = np.stack([archive[name] for name in meta["feature_names"]],axis=-1)
    admitted_y = labels.where(np.isfinite(labels) & baseline.notna())
    ranked_y = (admitted_y.rank(axis=1,pct=True)-.5)*3.46
    out = HERE / "runtime/models"
    fits,partitions = read(out / "fit_records.json"),read(out / "training_partitions.json")
    scores = load(out / "scores.csv")
    assert len(fits) == len(partitions) == 42
    source_cells,prediction_cells,max_coef_error,max_prediction_error,max_saved_prediction_error = 0,0,0.,0.,0.
    for row,split in zip(fits,partitions,strict=True):
        day = pd.Timestamp(row["decision"])
        assert row["decision"] == split["decision"] and split["fitted"]
        train = pd.DatetimeIndex(split["train_months"])
        valid = pd.DatetimeIndex(split["validation_months"])
        assert list(split["train_months"]) == row["normalization_months"]
        assert len(valid) == 6 and train.intersection(valid).empty
        assert ends.reindex(train).le(valid[0]).all() and ends.reindex(valid).le(day).all()
        assert train.max() < day and valid.max() < day
        positions = baseline.index.get_indexer(train)
        full = raw[positions].reshape(-1,len(meta["feature_names"]))
        median,scale = np.full(full.shape[1],np.nan),np.full(full.shape[1],np.nan)
        for column in range(full.shape[1]):
            values = full[:,column]
            values = values[np.isfinite(values)]
            if len(values):
                ordered = np.sort(values)
                m = float(np.median(ordered))
                deviation = np.sort(np.abs(values-m))
                median[column],scale[column] = m,(float(np.median(deviation))+1e-12)*1.4826
                source_cells += 2
        file = Path(row["model_path"])
        assert hashlib.sha256(file.read_bytes()).hexdigest() == row["model_sha256"]
        saved = np.load(file,allow_pickle=False)
        np.testing.assert_array_equal(saved["median"],median)
        np.testing.assert_array_equal(saved["scale"],scale)
        y = ranked_y.reindex(train).to_numpy().ravel()
        mask = np.isfinite(y) & np.isfinite(full).any(axis=1)
        transformed = np.clip((full[mask]-median)/scale,-3,3)
        x = np.where(np.isnan(transformed),0.,transformed)
        augmented = np.vstack([x,np.sqrt(.05)*np.eye(x.shape[1])])
        augmented_y = np.r_[y[mask],np.zeros(x.shape[1])]
        expected = lstsq(augmented,augmented_y,lapack_driver="gelsd")[0]
        coefficient_error = float(np.max(np.abs(expected-saved["coefficients"])))
        assert coefficient_error < 1e-7,(day,coefficient_error)
        active = baseline.loc[day].notna().to_numpy() & np.isfinite(raw[baseline.index.get_loc(day)]).any(axis=1)
        live = raw[baseline.index.get_loc(day)][active]
        transformed = np.clip((live-median)/scale,-3,3)
        live = np.where(np.isnan(transformed),0.,transformed)
        observed = scores.loc[day].to_numpy()[active]
        predicted = live @ expected
        error = float(np.max(np.abs(predicted-observed)))
        assert error < 1e-7,(day,error)
        saved_error = float(np.max(np.abs(live @ saved["coefficients"]-observed)))
        assert saved_error < 1e-12
        prediction_cells += len(observed)
        max_coef_error,max_prediction_error = max(max_coef_error,coefficient_error),max(max_prediction_error,error)
        max_saved_prediction_error = max(max_saved_prediction_error,saved_error)
    groups,group_error,stats = 0,0.,[]
    for split in ["all","first_half","second_half"]:
        folder = out / "diagnostics" / split
        f,r = load(folder / "factor.csv"),load(folder / "returns.csv")
        nav = load(folder / "analysis/group_equity.csv")
        ics,running = [],np.ones(5)
        for day in nav.index:
            paired = pd.DataFrame(dict(f=f.loc[day],r=r.loc[day])).dropna()
            ordered = paired.sort_values("f",kind="stable")
            bins = np.searchsorted(np.linspace(1,len(ordered),6)[1:],np.arange(1,len(ordered)+1),side="left")
            for group in range(5):
                values = ordered.r.to_numpy()[bins==group]
                running[group] *= 1+sum(float(v) for v in values)/len(values)
                error = abs(running[group]-nav.at[day,f"Group_{group+1}"])
                assert error < 1e-12
                groups += 1
                group_error = max(group_error,error)
            ics.append(float(spearmanr(paired.f,paired.r).statistic))
        expected = dict(ic_mean=float(np.mean(ics)),ic_std=float(np.std(ics,ddof=1)),ir=float(np.mean(ics)/np.std(ics,ddof=1)),ic_positive_ratio=float(np.mean(np.array(ics)>0)))
        actual = read(folder / "analysis/ic_summary.json")
        for key,value in expected.items():
            assert abs(value-actual[key]) < .000051,(split,key)
        stats.append(dict(split=split,independent=expected,reported=actual))
    assert prediction_cells == 20379 and groups == 420
    save(HERE / "independent_verification.json",dict(
        actual_model_normalizers_and_coefficients_checked=42,independent_normalizer_scalar_cells=source_cells,
        independent_augmented_SVD_solutions=42,primary_prediction_cells=prediction_cells,
        max_absolute_coefficient_error=max_coef_error,max_absolute_independent_prediction_error=max_prediction_error,
        max_absolute_saved_linear_prediction_error=max_saved_prediction_error,
        actual_new_native_group_NAV_cells=groups,max_group_NAV_error=group_error,independent_IC_checks=stats,
        old_baseline_diagnostics_reused_not_recounted=True,no_funded_account_return_computed=True,goal_complete=False,
    ))
    print("INDEPENDENT_WIDE_RIDGE",prediction_cells,"predictions;42SVDsolves;420newFAgroupNAVcells")


if __name__ == "__main__":
    main()
