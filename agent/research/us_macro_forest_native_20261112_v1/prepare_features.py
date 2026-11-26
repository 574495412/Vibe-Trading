"""Native existing characteristics,causal macro products and pure-price labels."""

from pathlib import Path
import numpy as np
import pandas as pd

from common import HERE, read, save, sha
from backtest.loaders.cboe_vix import cboe_vix_session_inputs, vix_inputs_at_open
from src.factors.registry import Registry


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    p = read(HERE / "protocol.json")
    for path, digest in p["inputs"].items():
        assert sha(path) == digest, path
    source = Path(p["cached_feature_dir"])
    baseline = panel(source / "baseline.csv")
    features = {name: panel(source / (name + ".csv")) for name in p["stock_factor_ids"]}
    ends = pd.to_datetime(panel(source / "label_ends.csv").iloc[:, 0])
    price = panel(p["unit_price_path"])
    blocked = panel(p["nonordinary_path"])
    assert price.columns.equals(baseline.columns) and blocked.index.equals(price.index)
    labels = pd.DataFrame(np.nan, index=baseline.index, columns=baseline.columns)
    censored = []
    for day in baseline.index:
        end = ends.at[day]
        window = price.loc[day:end]
        good = window.notna().all() & ~blocked.loc[(blocked.index > day) & (blocked.index <= end)].any()
        labels.loc[day] = (price.loc[end] / price.loc[day] - 1).where(good & baseline.loc[day].notna())
        censored.append(
            dict(
                decision=day.date().isoformat(),
                label_end=end.date().isoformat(),
                known=int(labels.loc[day].notna().sum()),
            )
        )
    raw = Path(p["vix_source"]).read_bytes()
    admitted = cboe_vix_session_inputs(raw, price.index, source_sha256=sha(p["vix_source"]))
    macro = vix_inputs_at_open(admitted["data"], price.index).reindex(baseline.index)
    assert macro.observation_known.all() and (macro.source_session < macro.index).all()
    assert (macro.available_at <= macro.execution_at).all()
    state = pd.DataFrame(
        np.repeat((macro.vix_close / 100).to_numpy()[:, None], len(baseline.columns), axis=1),
        index=baseline.index,
        columns=baseline.columns,
    ).where(baseline.notna())
    registry = Registry()
    interactions = {}
    for name, value in features.items():
        ranked = (value.where(np.isfinite(value) & baseline.notna()).rank(axis=1, pct=True) - 0.5) * 3.46
        interactions["state_x_" + name] = registry.compute(
            "core_macro_state_interaction",
            dict(close=price.reindex(baseline.index), ranked_stock_characteristic=ranked, admitted_macro_state=state),
        )
    out = HERE / "runtime/features"
    out.mkdir(exist_ok=False)
    for name, value in {**features, "macro_vix_lagged": state, **interactions}.items():
        value.to_csv(out / (name + ".csv"))
    baseline.to_csv(out / "baseline.csv")
    labels.to_csv(out / "labels.csv")
    ends.to_csv(out / "label_ends.csv")
    macro.to_csv(out / "macro_clock.csv")
    evaluations = read(p["parent_prepared"])["markets"]["US"]["calendars"]["monthly"]["decisions"]
    assert pd.DatetimeIndex(evaluations).isin(baseline.index).all()
    save(
        out / "verification.json",
        dict(
            rows=len(baseline),
            stock_features=list(features),
            macro_features=["macro_vix_lagged"] + list(interactions),
            economic_characteristics=12,
            macro_states=1,
            total_macro_model_columns=25,
            not25independent_alphas=True,
            evaluations=evaluations,
            label_basis="Pure-share split-unit gross price return,allcashdividendsexcluded;notaccountNAV",
            label_known_counts=censored,
            macro_clock_exact_previous_xnys=True,
            source_first_seen_certified=False,
            original_predictor_cells_reused_without_tuning=True,
            live_stock_features_known_for_all_baseline_cells=bool(
                np.logical_or.reduce([v.notna().to_numpy() for v in features.values()])[
                    baseline.notna().to_numpy()
                ].all()
            ),
            source_dependencies={**p["inputs"], str(Path(__file__)): sha(Path(__file__))},
            goal_complete=False,
        ),
    )
    save(HERE / "registry_metadata.json", {name: registry.get(name).meta for name in p["factor_ids"]})
    print("PREPARED_FOREST_FEATURES", len(baseline), "months,25columns;noaccountreturns", flush=True)


if __name__ == "__main__":
    main()
