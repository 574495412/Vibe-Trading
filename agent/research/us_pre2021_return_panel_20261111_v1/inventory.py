"""Batch input diagnostics. Outputs are not factor admission or account returns."""
from datetime import datetime
from collections import Counter
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import exchange_calendars as xcals
import yaml

from prepare import HERE, STUDIES, read, sha, freeze


def main():
    plan = read(HERE / "protocol.json")
    assert sha(plan["source"]) == plan["source_sha256"]
    assert sha(plan["members"]) == plan["members_sha256"]
    params = dict(protocol_sha256=sha(HERE / "protocol.json"),
        price_bridge=str(STUDIES / "us_pre2021_complex_return_inputs_20261111_v1/runtime/cohort_candidates_v2/bridge.yaml"),
        simple_cash_growth_difference_threshold=0.0001,
        daily_absolute_adjusted_growth_review_threshold=0.4,
        diagnostics_only=True, thresholds_not_trading_parameters=True)
    params["price_bridge_sha256"] = sha(params["price_bridge"])
    freeze(HERE / "inventory_plan.json", params)
    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=True)
    predicate = ds.field("ticker").isin([r["label"] for r in plan["mapping"].values()])
    predicate &= (ds.field("date") >= datetime(2019, 1, 1)) & (ds.field("date") < datetime(2023, 1, 1))
    raw = ds.dataset(plan["source"], format="parquet").to_table(filter=predicate).to_pandas()
    raw["date"] = pd.DatetimeIndex(raw.date).as_unit("ns")
    assert not raw.duplicated(["ticker", "date"]).any()
    assert not raw["date"].isna().any()
    subset = runtime / "release_subset.parquet"
    if subset.exists():
        pd.testing.assert_frame_equal(raw, pd.read_parquet(subset))
    else:
        raw.to_parquet(subset, index=False)
    calendar = xcals.get_calendar("XNYS")
    sessions = calendar.sessions_in_range("2019-01-02", "2022-12-30")
    first_window = calendar.sessions_in_range("2020-01-02", "2020-12-31")
    primary = {r["symbol"].removesuffix(".US"): r for r in yaml.safe_load(open(params["price_bridge"]))["sources"]}
    groups = {s: g.set_index("date").sort_index() for s, g in raw.groupby("ticker", observed=True)}
    adj_panel, close_panel, report, exceptions = {}, {}, [], []
    growth_rows, split_rows, refs = [], [], {plan["source"]: plan["source_sha256"], plan["members"]: plan["members_sha256"]}
    for symbol, spec in plan["mapping"].items():
        g = groups.get(spec["label"])
        assert g is not None and len(g), (symbol, spec["label"])
        assert g.index.isin(sessions).all(), symbol
        assert np.isfinite(g.close).all() and g.close.gt(0).all(), symbol
        assert np.isfinite(g.adj_close).all() and g.adj_close.gt(0).all(), symbol
        f = g.reindex(sessions)
        adj_panel[symbol + ".US"] = f.adj_close
        close_panel[symbol + ".US"] = f.close
        initial = f.reindex(first_window).adj_close
        available = initial.notna() & initial.gt(0)
        full = f.adj_close.notna()
        path = primary[symbol]["path"]
        refs[path] = sha(path)
        price = pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip").reindex(sessions)
        ratio = price.close / f.close
        ratio = ratio[np.isfinite(ratio) & ratio.gt(0)]
        median = float(ratio.median()) if len(ratio) else None
        quote_growth = price.close / price.close.shift(1) - 1
        publisher_quote_growth = f.close / f.close.shift(1) - 1
        adjusted_growth = f.adj_close / f.adj_close.shift(1) - 1
        # Deliberately diagnostic: this formula does NOT handle noncash rights,
        # prove split units or certify dividend metadata. Never use it to fill.
        simple_cash_growth = (f.close + f.dividends) / f.close.shift(1) - 1
        difference = adjusted_growth - simple_cash_growth
        unexplained = difference.abs().gt(params["simple_cash_growth_difference_threshold"])
        extreme = adjusted_growth.abs().gt(params["daily_absolute_adjusted_growth_review_threshold"])
        for date in sessions[unexplained | extreme]:
            def finite(v):
                return float(v) if pd.notna(v) and np.isfinite(v) else None
            growth_rows.append(dict(symbol=symbol, publisher_label=spec["label"], date=str(date.date()),
                adjusted_growth=finite(adjusted_growth.loc[date]), simple_cash_growth=finite(simple_cash_growth.loc[date]),
                difference=finite(difference.loc[date]), publisher_close=finite(f.close.loc[date]),
                dividends=finite(f.dividends.loc[date]), stock_splits=finite(f.stock_splits.loc[date]),
                source=f.source.loc[date], simple_cash_identity_is_not_total_return_certification=True))
        events = g[g.stock_splits.notna() & g.stock_splits.ne(0) & g.stock_splits.ne(1)]
        for date, row in events.iterrows():
            split_rows.append(dict(symbol=symbol, publisher_label=spec["label"], date=str(date.date()),
                publisher_stock_splits_field=float(row.stock_splits), source=row.source, legal_kind_verified=False))
        missing = sessions[~full]
        interior = missing[(missing > g.index[0]) & (missing < g.index[-1])]
        both = pd.concat([quote_growth, publisher_quote_growth], axis=1).dropna()
        growth_diff = both.iloc[:, 0] - both.iloc[:, 1]
        row = dict(symbol=symbol, publisher_label=spec["label"], mapping_kind=spec["mapping_kind"],
            anchor_cik=spec["anchor_cik"], rows=len(g), first=str(g.index[0].date()), last=str(g.index[-1].date()),
            initial_window_complete=bool(available.all()), missing_initial_sessions=int((~available).sum()),
            interior_missing=[str(d.date()) for d in interior], source_counts=dict(Counter(g.source)),
            primary_price_comparison_rows=len(ratio), primary_close_over_publisher_close_median=median,
            primary_close_over_publisher_close_min=float(ratio.min()) if len(ratio) else None,
            primary_close_over_publisher_close_max=float(ratio.max()) if len(ratio) else None,
            primary_quote_growth_mismatch_gt_1bp=int(growth_diff.abs().gt(.0001).sum()),
            simple_cash_identity_difference_gt_1bp=int(unexplained.sum()), extreme_adjusted_growth_count=int(extreme.sum()),
            issuer_class_and_total_return_admitted=False)
        report.append(row)
        if not available.all() or len(interior):
            exceptions.append(row)
    pd.DataFrame(adj_panel, index=sessions).to_csv(runtime / "published_adjusted_close_candidates.csv", index_label="date")
    pd.DataFrame(close_panel, index=sessions).to_csv(runtime / "published_close_candidates.csv", index_label="date")
    freeze(HERE / "inventory.json", dict(protocol_sha256=sha(HERE / "protocol.json"), members=505,
        mapped_labels_available=len(report), rows=len(raw), initial_windows_complete=sum(r["initial_window_complete"] for r in report),
        initial_window_exceptions=[r["symbol"] for r in report if not r["initial_window_complete"]],
        panel_rows=len(sessions), panel_columns=len(adj_panel), raw_subset_path=str(subset), raw_subset_sha256=sha(subset),
        member_review=report, exceptions=exceptions, price_semantics_not_inferred=True,
        source_vintage_certified=False, factor_analysis_calls=0, native_strategy_accounts=0, production_eligible=False))
    freeze(HERE / "growth_review_leads.json", dict(rows=growth_rows, count=len(growth_rows),
        interpretation="Simple cash formula discrepancy is a review lead, not proof that publisher or native history is wrong"))
    freeze(HERE / "split_review_leads.json", dict(rows=split_rows, count=len(split_rows), field_is_not_legal_share_quantity=True))
    freeze(HERE / "source_references.json", refs)
    print(dict(original_members=505, available_mapped_labels=len(report), rows=len(raw),
        complete_initial_windows=sum(r["initial_window_complete"] for r in report),
        missing_initial=[r["symbol"] for r in report if not r["initial_window_complete"]],
        growth_review_leads=len(growth_rows), split_field_leads=len(split_rows), native_accounts=0))


if __name__ == "__main__":
    main()
