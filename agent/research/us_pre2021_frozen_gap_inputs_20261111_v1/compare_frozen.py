"""Compare real source observations; never fit a unit factor or calculate returns."""
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from common import HERE, STUDIES, read, save, sha


def compare(left, right):
    days = left.index.intersection(right.index)
    fields = {}
    for name in ("open", "high", "low", "close", "volume"):
        a, b = left.loc[days, name].to_numpy(), right.loc[days, name].to_numpy()
        ok = np.isfinite(a) & np.isfinite(b) & (b > 0)
        rel = np.abs(a[ok] / b[ok] - 1)
        # Published OHLC is serialized as float32; this only reports that envelope.
        env = np.finfo(np.float32).eps * np.maximum(1, np.abs(b[ok]))
        matched = np.abs(a[ok] - b[ok]) <= env
        fields[name] = dict(comparable_rows=int(ok.sum()), within_float32_envelope=int(matched.sum()),
            median_relative_difference=float(np.median(rel)) if len(rel) else None,
            maximum_relative_difference=float(np.max(rel)) if len(rel) else None,
            median_left_over_right=float(np.median(a[ok] / b[ok])) if ok.any() else None,
            not_within_envelope_dates=days[ok][~matched].strftime("%Y-%m-%d").tolist())
    return dict(overlap_rows=len(days), fields=fields)


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs_sha256"].items():
        assert sha(path) == digest
    units = STUDIES / "broad_price_units_20261105_v1"
    inventory = read(units / "unit_inventory.json")
    raw_file = Path(inventory["release_subset_file"])
    assert sha(raw_file) == inventory["release_subset_sha256"]
    raw = pd.read_parquet(raw_file)
    raw["date"] = pd.DatetimeIndex(raw.date).as_unit("ns")
    normalized = pd.read_parquet(units / "nominal_price_candidates.parquet")
    normalized["date"] = pd.DatetimeIndex(pd.to_datetime(normalized.date)).as_unit("ns")
    cohort = read(STUDIES / "us_pre2021_terminal_events_20261111_v1/cohort_extension.json")
    primary = {r["symbol"].removesuffix(".US"):r for r in yaml.safe_load(Path(cohort["bridge_path"]).read_text())["sources"]}
    alternate_receipts = read(STUDIES / "us_pre2021_terminal_events_20261111_v1/runtime/required_quote_windows_v1/receipts.json")
    alternates = {r["symbol"].removesuffix(".US"):r for r in alternate_receipts if r.get("status") == "captured"}
    out = HERE / "runtime/frozen_candidates_v2"
    out.mkdir(exist_ok=False)
    rows = []
    for item in protocol["targets"]:
        symbol = item["symbol"]
        row = dict(symbol=symbol, original_2020_cik=item["raw_2020_cik"], source_replaced=False)
        if not item["candidate_available"]:
            row.update(status="absent_from_frozen_archive")
            rows.append(row)
            continue
        selection = normalized.loc[normalized.historical_symbol.eq(symbol)].set_index("date").sort_index().loc["2020":"2022"]
        assert selection.error.isna().all()
        label, = selection.package_label.unique()
        original = raw.loc[raw.ticker.eq(label)].set_index("date").sort_index().loc[selection.index]
        assert original.index.equals(selection.index)
        frame = pd.DataFrame({k:selection["nominal_candidate_"+k].astype(float) for k in ("open", "high", "low", "close")})
        frame["volume"] = original.volume.astype(float)
        assert np.isfinite(frame.to_numpy()).all() and (frame.volume >= 0).all()
        clean = validate_ohlc(frame, strategy="raise")
        assert clean.index.equals(frame.index)
        file = out / (symbol + ".csv")
        frame.to_csv(file, index_label="date")
        existing = pd.read_csv(primary[symbol]["path"], index_col=0, parse_dates=True, float_precision="round_trip")
        row.update(status="conditional_price_candidate", path=str(file), sha256=sha(file), rows=len(frame),
            first=str(frame.index[0].date()), last=str(frame.index[-1].date()), package_label=label,
            source_kind=selection.provider_source.unique().tolist(),
            original_release_file=str(raw_file), original_release_sha256=sha(raw_file),
            vendor_unit_factors=selection[["unit_factor_numerator", "unit_factor_denominator"]].drop_duplicates().to_dict("records"),
            primary_source_path=primary[symbol]["path"], primary_source_sha256=sha(primary[symbol]["path"]),
            comparison_to_primary=compare(frame, existing),
            volume_preserved_as_published_not_unit_certified=True, dividends_or_entitlements_not_converted=True,
            action_history_completeness_not_certified=True)
        alt = alternates.get(symbol)
        if alt:
            assert sha(alt["path"]) == alt["sha256"]
            other = pd.read_csv(alt["path"], index_col=0, parse_dates=True, float_precision="round_trip")
            row["comparison_to_native_noadjust_alternate"] = dict(path=alt["path"], sha256=alt["sha256"], **compare(frame, other))
        rows.append(row)
        print("COMPARE_FROZEN",symbol,len(frame),row["comparison_to_primary"]["fields"]["close"]["maximum_relative_difference"],flush=True)
    save(HERE / "frozen_source_comparison.json", dict(rows=rows, actual_candidates=13, absent=2,
        comparisons_are_diagnostics_not_identity_or_unit_certification=True, fitted_scaling_factors=0,
        any_primary_source_replaced=False, factor_or_account_returns_computed=False, production_eligible=False))


if __name__ == "__main__": main()
