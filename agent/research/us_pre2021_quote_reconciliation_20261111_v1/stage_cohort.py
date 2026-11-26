"""Keep all 505 members while integrating explicit conditional quote candidates."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from common import HERE, ROOT, PRIOR, read, save, sha


def main():
    original = read(PRIOR / "cohort_review.json")
    profiles = {r["symbol"]:r for r in read(original["profiles_path"])}
    amendments = read(HERE / "observed_amendment_review.json")
    lineage = read(HERE / "VIAC_lineage_review.json")
    aliases = read(HERE / "legal_review.json")
    coverage = read(PRIOR / "window_gap_review.json")
    alternates = {r["symbol"]:r for r in read(coverage["comparisons_path"])}
    members_path = HERE.parent / "us_pre2021_universe_inputs_20261111_v1/members.json"
    members = {r["symbol"]:r for r in read(members_path)["rows"]}
    links_path = HERE.parent / "broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json"
    links = read(links_path)["members"]
    out = HERE / "runtime/cohort_candidates_v1"
    out.mkdir(exist_ok=False)
    transfers = {
        "GRMN":dict(date="2021-12-07", direction="Nasdaq to NYSE",
            source="https://www.garmin.com/en-US/blog/general/garmin-announces-move-to-new-york-stock-exchange/"),
        "HST":dict(date="2020-11-02", direction="NYSE to Nasdaq",
            source="https://ir.hosthotels.com/news-releases/news-release-details/host-hotels-resorts-announces-transfer-nasdaq-stock-market"),
    }
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(),
        cohort_source_sha256=sha(members_path), source_profiles_sha256=sha(original["profiles_path"]),
        member_count=505, preserve_original_full_membership=True,
        range_amendment_symbols=["CAT", "COO", "CVS", "ROP"],
        conditional_lineage_symbol="VIAC", whole_alternate_files=transfers,
        whole_source_selection="Complete alternate frames plus primary transfer notices; no account results used",
        no_new_eligibility_or_return_selection=True, full_strategy_admission=False))
    changed, provenance = {}, []
    for symbol in ("CAT", "COO", "CVS", "ROP"):
        row = amendments["prepared_frames"][symbol]
        changed[symbol] = dict(row, operation="observed high/low source amendment", conditional=True)
    changed["VIAC"] = dict(path=lineage["path"], sha256=lineage["sha256"],
        operation="CBS/VIAC/PARA Class B dated lineage with 12 conditional observed-bar amendments", conditional=True)
    for symbol, facts in transfers.items():
        assert members[symbol]["raw_source_cik"] == links[symbol]["issuer_cik"]
        assert links[symbol]["status"] == "HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED"
        assert profiles[symbol]["first"] == facts["date"]
        row = alternates[symbol]
        assert row["complete_structural_quote_window"] and row["positive_close_ratio_median"] == 1
        changed[symbol] = dict(path=row["path"], sha256=row["sha256"], operation="complete Longbridge NoAdjust alternate file", conditional=True)
        provenance.append(dict(symbol=symbol, issuer_cik=links[symbol]["issuer_cik"], transfer=facts,
            source_first_date_matches_transfer=True, quote_provider_reset_cause_certified=False,
            source_fields_not_spliced=True, alternate_overlap_review=row))
    expected = xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31")
    rows, frames = [], {}
    for symbol, profile in sorted(profiles.items()):
        source = changed.get(symbol, profile)
        assert sha(source["path"]) == source["sha256"]
        frame = pd.read_csv(source["path"], index_col=0, parse_dates=True, float_precision="round_trip")
        assert frame.index.is_unique and frame.index.is_monotonic_increasing and frame.index.isin(expected).all()
        validate_ohlc(frame, strategy="raise")
        assert np.isfinite(frame.to_numpy()).all() and frame.volume.ge(0).all()
        frames[symbol] = frame
        rows.append(dict(symbol=symbol + ".US", type="csv", path=source["path"], columns={}))
    assert set(frames) == set(members) and len(frames) == 505
    bridge = out / "bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=rows), sort_keys=False))
    loaded = DataLoader(config_path=bridge).fetch([r["symbol"] for r in rows], "2019-01-01", "2022-12-31", interval="1D")
    assert len(loaded) == 505
    for symbol, frame in frames.items():
        actual = loaded[symbol + ".US"]
        assert actual.index.equals(frame.index)
        np.testing.assert_allclose(actual[["open", "high", "low", "close", "volume"]], frame, rtol=1e-14, atol=1e-12)
    exceptions = []
    for symbol, frame in frames.items():
        missing = expected.difference(frame.index)
        if len(missing):
            exceptions.append(dict(symbol=symbol, observed_rows=len(frame), first=str(frame.index[0].date()), last=str(frame.index[-1].date()),
                missing_prefix=[str(d.date()) for d in missing[missing < frame.index[0]]],
                missing_tail=[str(d.date()) for d in missing[missing > frame.index[-1]]],
                missing_interior=[str(d.date()) for d in missing[(missing >= frame.index[0]) & (missing <= frame.index[-1])]],
                reason="UNCLASSIFIED pending issuer/source/listing/termination review"))
    save(HERE / "cohort_candidate_review.json", dict(candidate_source_members=505, native_local_loader_frames=505,
        candidate_rows=sum(len(f) for f in frames.values()), structurally_complete_windows=sum(f.index.equals(expected) for f in frames.values()),
        original_rows=original["source_rows"], original_native_kept_rows=original["native_local_loader_rows"],
        observed_additional_sessions=sum(len(frames[s].index.difference(pd.read_csv(profiles[s]["path"], index_col=0, parse_dates=True).index)) for s in changed),
        observed_invalid_bar_candidates_replaced=17, original_structural_exception_bars_remaining=0,
        changed_source_symbols=sorted(changed), source_changes=changed, transfer_reviews=provenance,
        remaining_quote_exceptions=exceptions, remaining_quote_exception_symbols=len(exceptions),
        bridge_path=str(bridge), original_membership_preserved=True, no_original_file_overwritten=True,
        all_prices_are_candidates_not_independently_certified_as_traded=True,
        frozen_release_unit_and_vintage_assumptions_preserved=True,
        factor_return_panel_ready=False, full_strategy_universe_ready=False,
        new_native_accounts=0, actual_new_benches=0, orders_submitted=0))
    print("COHORT_CANDIDATES", len(loaded), "frames", sum(len(f) for f in frames.values()), "rows",
        sum(f.index.equals(expected) for f in frames.values()), "full structural windows", flush=True)


if __name__ == "__main__":
    main()
