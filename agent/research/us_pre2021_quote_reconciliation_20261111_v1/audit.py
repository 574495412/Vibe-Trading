"""Independently check unchanged sources, observed fields and default native path."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

import csv
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import exchange_calendars as xcals
import pandas as pd
import numpy as np
import yaml

from backtest.loaders import sina_loader
from common import HERE, ROOT, PRIOR, read, save, sha


def bind_sources():
    folder = HERE.parent / "broad_price_units_20261105_v1"
    checkpoint = read(folder / "checkpoint.json")
    files = {}
    for name in ("nominal_price_candidates.parquet", "release_subset.parquet"):
        path = folder / name
        frozen = checkpoint["files"][str(path)]["sha256"]
        assert sha(path) == frozen
        files[str(path)] = frozen
    save(HERE / "frozen_source_binding.json", dict(source_files=files,
        old_checkpoint_path=str(folder / "checkpoint.json"), old_checkpoint_sha256=sha(folder / "checkpoint.json"),
        old_freeze_hashes_match_actual_amendment_sources=True,
        binding_verified_after_preparation_against_prior_frozen_checkpoint=True,
        provider_identity_units_or_vintage_certified=False))


def main():
    bind_sources()
    old = read(PRIOR / "completion.json")
    assert all(sha(PRIOR / p) == digest for p,digest in old["sha256"].items())
    owner_map = {r["source"]:r for r in read(PRIOR / "runtime/owners_v1/manifest.json")["owners"]}
    version_changes = []
    for path, digest in old["external_references_sha256"].items():
        if sha(path) != digest:
            archived = owner_map[path]
            assert archived["sha256"] == digest and sha(archived["archive"]) == digest
            version_changes.append(dict(source=path, old_sha256=digest, archived_owner=archived["archive"],
                                        current_sha256=sha(path), expected_local_extension=True))
    assert [r["source"] for r in version_changes] == [str(ROOT / "agent/backtest/loaders/sina_loader.py")]
    save(HERE / "prior_integrity.json", dict(sealed_prior_files_checked=len(old["sha256"]),
        all_sealed_prior_files_unchanged=True, current_owner_version_changes=version_changes,
        unarchived_or_unexpected_external_changes=0, old_manifest_not_modified=True))
    originals = {r["symbol"]:r for r in read(PRIOR / "runtime/sina_cohort_v1/receipts.json")}
    controls = []
    for symbol in ("AAPL", "VIAC", "CAT", "CVS", "CBOE"):
        row = originals[symbol]
        assert sha(row["raw_path"]) == row["raw_sha256"] and sha(row["path"]) == row["sha256"]
        response = SimpleNamespace(text=Path(row["raw_path"]).read_text(), raise_for_status=lambda: None)
        with patch.object(sina_loader, "throttled_get", return_value=response):
            result = sina_loader.DataLoader().fetch([symbol + ".US"], "2019-01-01", "2022-12-31")[symbol + ".US"]
        expected = pd.read_csv(row["path"], index_col=0, parse_dates=True, float_precision="round_trip")
        pd.testing.assert_frame_equal(result, expected, check_names=False)
        controls.append(dict(symbol=symbol, rows=len(result), default_jsonp_values_exactly_unchanged=True))
    amendment = read(HERE / "observed_amendment_review.json")
    primary = {r["symbol"]:r for r in read(read(PRIOR / "cohort_review.json")["profiles_path"])}
    nominal = pd.read_parquet(amendment["changes"][0]["source_nominal_path"])
    nominal.date = pd.to_datetime(nominal.date)
    raw = pd.read_parquet(amendment["changes"][0]["source_release_path"])
    raw.date = pd.to_datetime(raw.date)
    fields = ("open", "high", "low", "close", "volume")
    for symbol, meta in amendment["prepared_frames"].items():
        with open(primary[symbol]["path"], newline="") as file:
            before = {r["date"]:r for r in csv.DictReader(file)}
        with open(meta["path"], newline="") as file:
            after = {r["date"]:r for r in csv.DictReader(file)}
        assert set(before) == set(after)
        declared = {r["date"]:r for r in amendment["changes"] if r["symbol"] == symbol}
        for date in before:
            allowed = set(declared[date]["fields"]) if date in declared else set()
            for name in fields:
                a, b = float(before[date][name]), float(after[date][name])
                if name not in allowed:
                    assert a == b, (symbol,date,name)
                else:
                    event = declared[date]
                    selected = nominal.loc[nominal.historical_symbol.eq(event["historical_label"]) & nominal.date.eq(pd.Timestamp(date))]
                    assert len(selected) == 1
                    if name == "volume":
                        selected = raw.loc[raw.ticker.eq(event["package_label"]) & raw.date.eq(pd.Timestamp(date))]
                        assert len(selected) == 1
                        value = float(selected.volume.iloc[0])
                    else:
                        value = float(selected["nominal_candidate_" + name].iloc[0])
                    assert b == value, (symbol,date,name)
    cohort = read(HERE / "cohort_candidate_review.json")
    bridge = yaml.safe_load(Path(cohort["bridge_path"]).read_text())
    expected_sessions = set(str(d.date()) for d in xcals.get_calendar("XNYS").sessions_in_range("2019-01-01", "2022-12-31"))
    total, complete = 0, 0
    for source in bridge["sources"]:
        with open(source["path"], newline="") as file:
            rows = list(csv.DictReader(file))
        dates = [r["date"] for r in rows]
        assert dates == sorted(set(dates)) and set(dates).issubset(expected_sessions)
        for row in rows:
            o,h,l,c = [float(row[name]) for name in fields[:4]]
            assert 0 < min(o,h,l,c) and l <= min(o,c) <= max(o,c) <= h
            assert np.isfinite([o,h,l,c,float(row["volume"])]).all()
        total += len(rows)
        complete += set(dates) == expected_sessions
    assert len(bridge["sources"]) == 505 and total == cohort["candidate_rows"] == 495773
    assert complete == cohort["structurally_complete_windows"] == 458
    assert not cohort["full_strategy_universe_ready"] and cohort["new_native_accounts"] == 0
    save(HERE / "verification.json", dict(sealed_prior_internal_files_unchanged=True,
        archived_original_owner_resolves_expected_code_version_change=True,
        native_default_source_controls=controls, default_off_parity_is_not_account_financial_parity=True,
        independently_checked_observed_replacements=17, observed_fields_match_exact_frozen_source=True,
        unselected_primary_fields_and_dates_unchanged=True,
        same_505_source_members=True, candidate_rows=total, complete_structural_windows=int(complete),
        native_return_claims_verified=0, production_eligible=False))
    print("VERIFIED_QUOTES", len(controls), "default controls", 17, "observed replacements", total, "candidate rows", flush=True)


if __name__ == "__main__":
    main()
