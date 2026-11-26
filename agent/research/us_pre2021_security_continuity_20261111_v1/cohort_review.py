"""Profile real source bars and read them through the native local loader.

This is input diagnostics, not a return engine or an eligibility selection.
Missing prefixes/tails and nominal-price jumps never create action terms.
"""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

import argparse
from collections import Counter
from datetime import datetime, timezone

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from capture_sources import HERE, read, save, sha

FIELDS = ["open", "high", "low", "close", "volume"]


def dates(index):
    return [str(d.date()) for d in index]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=("cohort_review_v1", "cohort_review_v2"))
    out = HERE / "runtime" / parser.parse_args().stage
    out.mkdir(exist_ok=False)
    members_path = HERE.parent / "us_pre2021_universe_inputs_20261111_v1/members.json"
    members = read(members_path)["rows"]
    symbols = sorted(r["symbol"] for r in members)
    original = read(HERE / "runtime/sina_cohort_v1/receipts.json")
    sources = {r["symbol"]: dict(r, provider="Sina native JSONP unadjusted")
               for r in original if r["status"] == "captured"}
    gaps = {r["symbol"] for r in original if r["status"] != "captured"}
    fallback = read(HERE / "runtime/cohort_fallback_v1/receipts.json")
    replacements = [r for r in fallback if not r["control"] and r["status"] == "captured"]
    assert {r["symbol"] for r in replacements} == gaps == {"COO", "ROP"}
    for row in replacements:
        sources[row["symbol"]] = dict(row, provider="Longbridge NoAdjust fallback")
    aliases = read(HERE / "composed_alias_review.json")
    for row in aliases["relations"]:
        symbol = row["canonical_symbol"].removesuffix(".US")
        sources[symbol] = dict(row, symbol=symbol, provider="Sina native dated same-share lineage")
    assert set(sources) == set(symbols) and len(symbols) == 505
    expected = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31")
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(),
        grain="one source observation per anchored security per US daily session",
        member_source_sha256=sha(members_path), symbols=symbols,
        expected_sessions=dates(expected), price_jump_diagnostic_absolute_threshold=0.40,
        jump_diagnostic_is_not_an_action_or_factor_label=True,
        source_rows_not_filled_or_repaired=True, strategy_input_admission=False))
    profiles, bridges, canonical, jumps = [], [], {}, []
    for symbol in symbols:
        row = sources[symbol]
        assert sha(row["path"]) == row["sha256"]
        frame = pd.read_csv(row["path"], index_col=0, parse_dates=True, float_precision="round_trip")
        assert set(FIELDS).issubset(frame) and len(frame)
        assert frame.index.tz is None and frame.index.equals(frame.index.normalize())
        assert frame.index.is_unique and frame.index.is_monotonic_increasing
        assert frame.index.isin(expected).all()
        numeric = frame[FIELDS].to_numpy(dtype=float)
        nonfinite = ~np.isfinite(numeric).all(axis=1)
        negative_volume = frame.volume.lt(0).to_numpy()
        clean = validate_ohlc(frame[FIELDS].copy(), strategy="drop")
        invalid = frame.index.difference(clean.index)
        missing = expected.difference(frame.index)
        inside = missing[(missing >= frame.index[0]) & (missing <= frame.index[-1])]
        first, last = str(frame.index[0].date()), str(frame.index[-1].date())
        # Consecutive-source-row close changes are leads only. Neither missing
        # sessions nor these nominal changes are interpreted as economic returns.
        change = frame.close.pct_change(fill_method=None)
        for day in change.index[change.abs().ge(0.40)]:
            at = frame.index.get_loc(day)
            jumps.append(dict(symbol=symbol, date=str(day.date()),
                previous_source_date=str(frame.index[at - 1].date()),
                previous_nominal_close=float(frame.close.iloc[at - 1]),
                nominal_close=float(frame.at[day, "close"]),
                nominal_change=float(change.loc[day]) if np.isfinite(change.loc[day]) else None,
                arithmetic_defined=bool(np.isfinite(change.loc[day])),
                meaning="UNCLASSIFIED: market move, action, ticker reuse or source defect; not a return label"))
        profile = dict(symbol=symbol, provider=row["provider"], path=row["path"], sha256=row["sha256"],
            rows=len(frame), columns=list(frame.columns), first=first, last=last,
            missing_prefix=dates(missing[missing < frame.index[0]]),
            missing_tail=dates(missing[missing > frame.index[-1]]), missing_interior=dates(inside),
            missing_sessions=len(missing), invalid_ohlc_dates=dates(invalid),
            nonfinite_dates=dates(frame.index[nonfinite]), negative_volume_dates=dates(frame.index[negative_volume]),
            zero_volume_rows=int(frame.volume.eq(0).sum()), duplicate_dates=0,
            complete_structural_quote_window=not len(missing) and not len(invalid) and not nonfinite.any() and not negative_volume.any(),
            complete_historical_identity_actions_certified=False, native_account_admitted=False)
        profiles.append(profile)
        bridges.append(dict(symbol=symbol + ".US", type="csv", path=row["path"], columns={}))
        # Mirror only the documented loader normalization so every filtered
        # observation remains attributable; this is not a repaired source file.
        canonical[symbol + ".US"] = validate_ohlc(frame[FIELDS].dropna(subset=FIELDS[:4]), strategy="drop")
    config = out / "bridge.yaml"
    config.write_text(yaml.safe_dump(dict(sources=bridges), sort_keys=False))
    loaded = DataLoader(config_path=config).fetch([r["symbol"] for r in bridges], "2019-01-01", "2022-12-31", interval="1D")
    assert set(loaded) == set(canonical)
    for symbol, target in canonical.items():
        actual = loaded[symbol]
        assert actual.index.equals(target.index), symbol
        np.testing.assert_allclose(actual[FIELDS], target[FIELDS], rtol=1e-14, atol=1e-12, equal_nan=True, err_msg=symbol)
    save(out / "profiles.json", profiles)
    save(out / "nominal_price_jump_leads.json", jumps)
    counts = Counter(r["provider"] for r in profiles)
    summary = dict(anchor="2020-12-31 frozen 505-security membership", window=["2019-01-01", "2022-12-31"],
        expected_sessions_per_full_window=len(expected), source_symbols=len(profiles), source_rows=sum(r["rows"] for r in profiles),
        native_local_loader_frames=len(loaded), native_local_loader_rows=sum(len(r) for r in loaded.values()),
        provider_counts=dict(counts), complete_structural_quote_windows=sum(r["complete_structural_quote_window"] for r in profiles),
        securities_with_missing_prefix=sum(bool(r["missing_prefix"]) for r in profiles),
        securities_with_missing_tail=sum(bool(r["missing_tail"]) for r in profiles),
        securities_with_interior_gaps=sum(bool(r["missing_interior"]) for r in profiles),
        invalid_ohlc_rows=sum(len(r["invalid_ohlc_dates"]) for r in profiles),
        nonfinite_rows=sum(len(r["nonfinite_dates"]) for r in profiles),
        negative_volume_rows=sum(len(r["negative_volume_dates"]) for r in profiles),
        zero_volume_rows=sum(r["zero_volume_rows"] for r in profiles),
        unclassified_nominal_jump_leads=len(jumps),
        five_dated_aliases_integrated=True, failed_original_sources_preserved=True,
        primary_panel_mixes_intra_bar_providers=False, adjusted_or_total_return_panel=False,
        full_strategy_universe_ready=False, new_native_accounts=0, orders_submitted=0,
        profiles_path=str(out / "profiles.json"), bridge_path=str(config),
        unresolved=["Historical issuer/share-class identity across all source periods",
            "Missing prefixes, interior sessions and post-terminal events require sourced review",
            "Nominal splits, cash distributions, mergers and spin-offs are not total-return factor inputs",
            "Corporate-action consideration and legal completion/availability/payment clocks before native accounts"])
    save(HERE / "cohort_review.json", summary)
    pd.DataFrame([dict(symbol=r["symbol"], provider=r["provider"], rows=r["rows"], first=r["first"], last=r["last"],
        missing_prefix=len(r["missing_prefix"]), missing_tail=len(r["missing_tail"]), missing_interior=len(r["missing_interior"]),
        invalid_ohlc=len(r["invalid_ohlc_dates"]), complete_structural_quote_window=r["complete_structural_quote_window"])
        for r in profiles]).to_csv(out / "coverage.csv", index=False)
    print("COHORT_REVIEW", {k: summary[k] for k in ("source_symbols", "source_rows", "native_local_loader_frames", "complete_structural_quote_windows", "invalid_ohlc_rows", "unclassified_nominal_jump_leads")}, flush=True)


if __name__ == "__main__":
    main()
