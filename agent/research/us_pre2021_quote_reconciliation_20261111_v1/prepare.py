"""Prepare explicitly conditional observed-bar candidates through native input APIs."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"] = "false"

from pathlib import Path
from datetime import datetime, timezone

from bs4 import BeautifulSoup
import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from common import HERE, ROOT, PRIOR, read, save, sha

FIELDS = ["open", "high", "low", "close", "volume"]


def csv(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol = read(HERE / "protocol.json")
    prior = read(PRIOR / "cohort_review.json")
    profiles = {r["symbol"]:r for r in read(prior["profiles_path"])}
    out = HERE / "runtime/observed_candidates_v1"
    out.mkdir(exist_ok=False)
    nominal_path = Path(protocol["auxiliary_frozen_nominal_candidates"])
    release_path = nominal_path.parent / "release_subset.parquet"
    nominal, release = pd.read_parquet(nominal_path), pd.read_parquet(release_path)
    nominal["date"] = pd.to_datetime(nominal.date)
    release["date"] = pd.to_datetime(release.date)
    changes, comparisons, bridge_rows, derived = [], [], [], {}
    for symbol, days in protocol["exceptions"].items():
        profile = profiles[symbol]
        assert sha(profile["path"]) == profile["sha256"]
        original = csv(profile["path"])
        historical = "PARA" if symbol == "VIAC" else symbol
        alt = nominal.loc[nominal.historical_symbol.eq(historical)].set_index("date").sort_index()
        assert alt.index.is_unique and alt.error.isna().all()
        a = alt[["nominal_candidate_" + name for name in FIELDS[:4]]].astype(float)
        a.columns = FIELDS[:4]
        overlap = a.index.intersection(original.index)
        positive = overlap[(a.loc[overlap, "close"] > 0) & (original.loc[overlap, "close"] > 0)]
        assert len(positive) >= 250
        # Floating-point serialization is reported, not an economic tuning
        # threshold. No factor score or account result enters this selection.
        aa, bb = a.loc[positive, "close"], original.loc[positive, "close"]
        envelope = np.maximum(1e-6, 2 * np.abs(np.spacing(aa.to_numpy(dtype=np.float32))).astype(float))
        matching = np.abs(aa.to_numpy() - bb.to_numpy()) <= envelope
        comparisons.append(dict(symbol=symbol, frozen_historical_label=historical,
            frozen_package_labels=alt.package_label.unique().tolist(), positive_overlap=len(positive),
            close_matching_float32_serialization=int(matching.sum()), close_ratio_median=float((aa / bb).median()),
            mismatch_dates=[str(d.date()) for d in positive[~matching]],
            original_provider_vintage_or_full_period_identity_certified=False,
            current_wrong_issuer_PARA_candidate_file_used=False))
        frame = original.copy()
        for date in days:
            day = pd.Timestamp(date)
            observed = a.loc[day].copy()
            before = original.loc[day, FIELDS].copy()
            fields = ["high", "low"]
            if before.eq(0).all():
                fields = FIELDS
                label = str(alt.at[day, "package_label"])
                raw = release.loc[release.ticker.eq(label) & release.date.eq(day)]
                assert len(raw) == 1 and raw.source.iloc[0] == "yahoo"
                unit = float(alt.at[day, "unit_factor_numerator"]) / float(alt.at[day, "unit_factor_denominator"])
                assert unit == 1, "Do not infer a VIAC share-volume conversion from price factors"
                observed["volume"] = float(raw.volume.iloc[0])
            else:
                # A range amendment may not hide a disagreement in open/close
                # units. Preserve the existing values and volume exactly.
                for name in ("open", "close"):
                    tolerance = max(1e-6, 2 * abs(float(np.spacing(np.float32(observed[name])))))
                    assert abs(float(observed[name] - before[name])) <= tolerance
            frame.loc[day, fields] = observed.loc[fields]
            changes.append(dict(symbol=symbol, date=date, fields=fields,
                before={k:float(v) for k,v in before.items()},
                observed_source={k:float(v) for k,v in observed.items()},
                after={k:float(v) for k,v in frame.loc[day, FIELDS].items()},
                source_nominal_path=str(nominal_path), source_nominal_sha256=sha(nominal_path),
                source_release_path=str(release_path), source_release_sha256=sha(release_path),
                historical_label=historical, package_label=str(alt.at[day, "package_label"]),
                candidate_only=True, source_contract_fully_admitted=False))
        validate_ohlc(frame, strategy="raise")
        untouched = original.index.difference(pd.DatetimeIndex(days))
        pd.testing.assert_frame_equal(frame.loc[untouched], original.loc[untouched])
        path = out / (symbol + ".csv")
        frame.to_csv(path, index_label="date")
        derived[symbol] = dict(path=str(path), sha256=sha(path), rows=len(frame))
        bridge_rows.append(dict(symbol=symbol + ".US", type="csv", path=str(path), columns={}))
    # Read the original legal source bytes, not just hand-entered identifiers.
    legal_files = read(HERE / "runtime/legal_files_v1/receipts.json")
    annual = next(r for r in legal_files if r["name"] == "CBS_2019_annual")
    assert annual["status"] == "captured" and sha(annual["path"]) == annual["sha256"]
    text = BeautifulSoup(Path(annual["path"]).read_text(), "html.parser").get_text(" ", strip=True)
    assert "remained an issued and outstanding share" in text and "December 5, 2019" in text
    legal = read(HERE / "legal_review.json")
    anchor = read(HERE.parent / "us_pre2021_universe_inputs_20261111_v1/members.json")["rows"]
    assert next(r for r in anchor if r["symbol"] == "VIAC")["raw_source_cik"] == legal["issuer_cik"]
    receipts = {r["symbol"]:r for r in read(HERE / "runtime/sources_v1/receipts.json") if r.get("kind") == "Sina_native_quote" and r["status"] == "captured"}
    expected = xcals.get_calendar("XNYS").sessions_in_range(*protocol["quote_window"])
    pieces = []
    for symbol, begin, end, clock in (("CBS", "2019-01-01", "2019-12-05", None),
            ("VIAC", "2019-12-05", "2022-02-17", legal["relations"][0]),
            ("PARA", "2022-02-17", "2023-01-01", legal["relations"][1])):
        source = derived[symbol] if symbol == "VIAC" else receipts[symbol]
        notice = clock or legal["relations"][0]
        known = pd.Timestamp(notice["publication_date"] + " 23:59:59", tz="America/New_York") + pd.Timedelta(hours=1)
        pieces.append(dict(provider_symbol=symbol + ".US", valid_from=begin, valid_to=end,
            issuer_cik=legal["issuer_cik"], share_class=legal["share_class"], quote_currency="USD", quantity_ratio=1,
            notice_source=notice["source"], notice_known_at=known.tz_convert("UTC").isoformat(),
            effective_open=xcals.get_calendar("XNYS").session_open(notice["effective"]).isoformat(),
            source_path=source["path"], source_sha256=source["sha256"]))
    composed, evidence = compose_ticker_lineage("VIAC.US", pieces, expected)
    path = out / "VIAC_lineage.csv"
    composed.to_csv(path, index_label="date")
    evidence.update(path=str(path), sha256=sha(path), rows=len(composed),
        relies_on_12_conditional_frozen_release_bar_replacements=True, complete_strategy_admission=False,
        original_middle_source=profiles["VIAC"]["path"], original_middle_sha256=profiles["VIAC"]["sha256"],
        supplemental_prefix_rows=int((composed.index < "2019-12-05").sum()),
        supplemental_tail_rows=int((composed.index >= "2022-02-17").sum()))
    bridge_rows.append(dict(symbol="VIAC_lineage.US", type="csv", path=str(path), columns={}))
    bridge = out / "bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=bridge_rows), sort_keys=False))
    loaded = DataLoader(config_path=bridge).fetch([r["symbol"] for r in bridge_rows], *protocol["quote_window"], interval="1D")
    assert len(loaded) == 6
    for row in bridge_rows:
        target = csv(row["path"])
        assert loaded[row["symbol"]].index.equals(target.index)
        np.testing.assert_allclose(loaded[row["symbol"]][FIELDS], target[FIELDS], rtol=1e-14, atol=1e-12)
    save(HERE / "observed_amendment_review.json", dict(changes=changes, comparisons=comparisons,
        candidate_bar_replacements=17, range_only_rows=5, full_zero_bar_rows=12,
        new_source_values_invented=False, original_sources_preserved=True,
        frozen_release_source_contract_conditions_preserved=True,
        quarantine_of_current_wrong_issuer_PARA_quote_unchanged=True,
        prepared_frames=derived, native_local_loader_frames=len(loaded), native_ohlc_check_passed=True,
        input_supporting_scenario_not_a_strategy_account=True, full_strategy_admission=False, new_accounts_run=0))
    save(HERE / "VIAC_lineage_review.json", evidence)
    print("OBSERVED_CANDIDATES", len(derived), "frames", len(changes), "bars", len(composed), "lineage rows", flush=True)


if __name__ == "__main__":
    main()
