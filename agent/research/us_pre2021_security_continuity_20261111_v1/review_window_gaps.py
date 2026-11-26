"""Compare complete alternate source files; never splice or admit securities."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from capture_sources import HERE, read, save, sha

FIELDS = ["open", "high", "low", "close", "volume"]


def main():
    review = read(HERE / "cohort_review.json")
    profiles = {r["symbol"]: r for r in read(review["profiles_path"])}
    receipts = read(HERE / "runtime/window_gap_quotes_v1/receipts.json")
    out = HERE / "runtime/window_gap_review_v1"
    out.mkdir(exist_ok=False)
    expected = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31")
    rows, bridges, clean_frames = [], [], {}
    for receipt in receipts:
        symbol = receipt["symbol"]
        primary = profiles[symbol]
        row = dict(symbol=symbol, status=receipt["status"], primary_rows=primary["rows"],
                   primary_missing_sessions=primary["missing_sessions"], primary_invalid_ohlc=len(primary["invalid_ohlc_dates"]))
        if receipt["status"] == "captured":
            assert sha(receipt["path"]) == receipt["sha256"] and sha(primary["path"]) == primary["sha256"]
            frame = pd.read_csv(receipt["path"], index_col=0, parse_dates=True, float_precision="round_trip")
            original = pd.read_csv(primary["path"], index_col=0, parse_dates=True, float_precision="round_trip")
            assert frame.index.is_unique and frame.index.is_monotonic_increasing and frame.index.isin(expected).all()
            assert np.isfinite(frame[FIELDS].to_numpy()).all() and frame.volume.ge(0).all()
            clean = validate_ohlc(frame.copy(), strategy="drop")
            overlap = original.index.intersection(frame.index)
            positive = overlap[(original.loc[overlap, "close"] > 0) & (frame.loc[overlap, "close"] > 0)]
            ratio = frame.loc[positive, "close"] / original.loc[positive, "close"]
            same_close = np.isclose(frame.loc[overlap, "close"], original.loc[overlap, "close"], atol=1e-6, rtol=0)
            same_volume = np.isclose(frame.loc[overlap, "volume"], original.loc[overlap, "volume"], atol=0, rtol=0)
            extra = frame.index.difference(original.index)
            row.update(path=receipt["path"], sha256=receipt["sha256"], rows=len(frame),
                overlap_sessions=len(overlap), additional_observed_sessions=len(extra),
                additional_sessions=[str(d.date()) for d in extra],
                missing_sessions=len(expected.difference(frame.index)), invalid_ohlc_dates=[str(d.date()) for d in frame.index.difference(clean.index)],
                complete_structural_quote_window=clean.index.equals(expected),
                positive_close_ratio_median=float(ratio.median()) if len(ratio) else None,
                overlap_close_matching_serialization_tolerance=int(same_close.sum()), overlap_volume_exact=int(same_volume.sum()),
                new_source_matches_are_not_full_identity_certification=True,
                primary_source_replaced=False, native_account_admitted=False)
            bridges.append(dict(symbol=symbol + ".US", type="csv", path=receipt["path"], columns={}))
            clean_frames[symbol + ".US"] = clean
        rows.append(row)
    bridge = out / "bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=bridges), sort_keys=False))
    loaded = DataLoader(config_path=bridge).fetch([r["symbol"] for r in bridges], "2019-01-01", "2022-12-31", interval="1D")
    assert set(loaded) == set(clean_frames)
    for symbol, target in clean_frames.items():
        assert loaded[symbol].index.equals(target.index)
        np.testing.assert_allclose(loaded[symbol][FIELDS], target[FIELDS], rtol=1e-14, atol=1e-12)
    save(out / "comparisons.json", rows)
    candidates = [r for r in rows if r.get("complete_structural_quote_window")]
    save(HERE / "window_gap_review.json", dict(attempted=len(rows), captured=len(bridges),
        failures_retained=[r["symbol"] for r in rows if r["status"] != "captured"],
        native_loader_frames=len(loaded), additional_observed_sessions=sum(r.get("additional_observed_sessions", 0) for r in rows),
        complete_alternate_structural_windows=len(candidates), complete_alternate_symbols=[r["symbol"] for r in candidates],
        comparisons_path=str(out / "comparisons.json"), original_primary_panel_preserved=True,
        full_strategy_admission=False, source_identity_and_actions_review_pending=True, new_native_accounts=0))
    print("WINDOW_GAP_REVIEW", len(rows), "attempts", len(bridges), "captured", len(candidates), "complete alternate windows", flush=True)


if __name__ == "__main__":
    main()
