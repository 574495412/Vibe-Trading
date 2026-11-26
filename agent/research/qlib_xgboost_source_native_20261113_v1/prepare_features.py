"""Native existing Registry views/model inputs, not portfolio returns."""
import hashlib
import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from backtest.loaders.alpha158_model_inputs import monthly_alpha158_inputs
from src.factors.registry import Registry

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def panel(p):
    return pd.read_csv(p, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol, frozen = read(HERE / "protocol.json"), read(HERE / "implementation_freeze.json")
    for name, digest in {**protocol["inputs"], **frozen["hashes"]}.items():
        assert sha(name) == digest, name
    if shutil.disk_usage(HERE).free < 1024**3:
        raise RuntimeError("Need1GiB free without removing original evidence")
    out = HERE / "runtime/features"
    out.mkdir(exist_ok=False)
    parent = ROOT / "agent/research/us_connors_vix_native_20261112_v1/runtime/inputs_full_history"
    price, blocked = panel(parent / "price.csv"), panel(parent / "nonordinary.csv")
    baseline = panel(ROOT / "agent/research/multifactor_50_rd_20261111_v1/runtime/features/baseline.csv")
    actual_baseline = panel(ROOT / "agent/research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv")
    dates, symbols = baseline.index, baseline.columns
    pd.testing.assert_frame_equal(baseline.reindex(actual_baseline.index), actual_baseline, check_exact=True)
    assert len(symbols) == 495 and len(dates) == 68 and len(actual_baseline) == 42
    assert price.columns.equals(symbols) and blocked.index.equals(price.index) and blocked.columns.equals(symbols)
    source = ROOT / "agent/research/broad_price_units_20261105_v1/nominal_price_candidates.parquet"
    keys = ["open", "high", "low", "close"]
    table = ds.dataset(source).to_table(columns=["historical_symbol", "date"] + ["nominal_candidate_" + k for k in keys],
             filter=ds.field("historical_symbol").isin([s[:-3] for s in symbols])).to_pandas()
    table["date"] = pd.to_datetime(table.date)
    ohlc = {key: table.pivot(index="date", columns="historical_symbol", values="nominal_candidate_" + key)
            .rename(columns=lambda s:s + ".US").reindex(index=price.index, columns=symbols).rename_axis(columns=None).astype(float) for key in keys}
    del table
    receipt = read(ROOT / "agent/research/github_candidates_data_20261110_v2/restored_volume.json")
    assert sha(receipt["panel"]) == receipt["panel_sha256"]
    volume = panel(receipt["panel"]).reindex(index=price.index, columns=symbols)
    registry = Registry()
    print("BUILDING_NATIVE158_MODEL_FIELDS", len(price), "sessions", flush=True)
    features = monthly_alpha158_inputs(ohlc, price, volume, blocked, baseline.notna(), registry)
    assert len(features) == 158 and all(f.index.equals(dates) and f.columns.equals(symbols) for f in features.values())
    np.savez_compressed(out / "features.npz", **{name:f.to_numpy(dtype=float) for name,f in features.items()})
    baseline.to_csv(out / "baseline.csv")
    monthly = price.groupby(price.index.to_period("M")).tail(1).index
    ends = pd.Series([monthly[monthly > d][0] for d in dates], index=dates)
    labels = pd.DataFrame(np.nan, index=dates, columns=symbols)
    for day, end in ends.items():
        window = price.loc[day:end]
        known = np.isfinite(window).all() & window.gt(0).all() & ~blocked.loc[day:end].iloc[1:].any()
        labels.loc[day] = (price.loc[end] / price.loc[day] - 1).where(known & baseline.loc[day].notna())
    labels.to_csv(out / "labels.csv")
    ends.to_csv(out / "label_ends.csv")
    # Native input future audit on the exact raw price/volume/event panels.
    cutoff = actual_baseline.index[21]
    changed_ohlc = {k:f.copy() for k,f in ohlc.items()}
    for f in changed_ohlc.values():
        f.loc[f.index > cutoff] *= 11
    changed_price, changed_volume, changed_blocked = price.copy(), volume.copy(), blocked.copy()
    changed_price.loc[price.index > cutoff] *= 7
    changed_volume.loc[volume.index > cutoff] *= 13
    changed_blocked.loc[blocked.index > cutoff] = True
    prefix_eligible = baseline.loc[:cutoff].notna()
    later = monthly_alpha158_inputs(changed_ohlc, changed_price, changed_volume, changed_blocked, prefix_eligible, registry)
    del changed_ohlc, changed_price, changed_volume, changed_blocked
    truncated = monthly_alpha158_inputs({k:f.loc[:cutoff] for k,f in ohlc.items()}, price.loc[:cutoff], volume.loc[:cutoff], blocked.loc[:cutoff], prefix_eligible, registry)
    cells = 0
    for name in features:
        pd.testing.assert_frame_equal(features[name].loc[:cutoff], later[name], check_exact=True)
        pd.testing.assert_frame_equal(features[name].loc[:cutoff], truncated[name], check_exact=True)
        cells += later[name].size
    counts = {name:dict(total_finite=int(f.notna().to_numpy().sum()), eval_finite=int(f.reindex(actual_baseline.index).notna().to_numpy().sum())) for name,f in features.items()}
    assert features["VWAP0"].isna().all().all()
    live = np.isfinite(np.stack([f.reindex(actual_baseline.index).to_numpy() for f in features.values()])).any(axis=0)
    base_mask = actual_baseline.notna().to_numpy()
    assert not (live & ~base_mask).any()
    missing_live = base_mask & ~live
    save(out / "metadata.json", dict(
        dates=[str(d.date()) for d in dates], symbols=list(symbols), feature_names=list(features),
        evaluations=[str(d.date()) for d in actual_baseline.index], coverage=counts,
        existing_registry_features=154, raw_price_references=4, actual_VWAP_admitted=False,
        all_missing_fields=[name for name,f in features.items() if not f.notna().any().any()],
        features_and_current_eligibility_future_prefix_cells_checked=cells,
        real_future_perturbation_and_truncation_exact=True,
        baseline_eval_cells_exact=True, live_eligibility_exact_baseline=bool(np.array_equal(live, base_mask)),
        qualified_stockmonths_without_any_model_field=int(missing_live.sum()),
        label_basis="split-unit price-only nextmonth;all interval closes known/no crossed nonordinary event",
        volume_source=receipt["panel"], volume_source_sha256=receipt["panel_sha256"],
        new_registry_definitions=0, new_core_factor_count=0, goal_complete=False,
    ))
    save(HERE / "feature_preparation_receipt.json", dict(
        protocol_sha256=sha(HERE / "protocol.json"), implementation_sha256=sha(__file__),
        outputs={str(p):sha(p) for p in out.iterdir() if p.is_file()},
        native_registry_metadata={name:registry.get(name).meta for name in registry.list(zoo="qlib158")},
        no_account_returns_computed=True,
    ))
    print("PREPARED_NATIVE_MODEL158", len(dates), "months;", cells, "future-prefix cells;VWAPunknown;baseline/live exact", flush=True)


if __name__ == "__main__":
    main()
