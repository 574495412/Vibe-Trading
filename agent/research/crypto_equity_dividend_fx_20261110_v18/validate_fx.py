"""Independent HTML-table, as-of lookup and per-share reconciliation."""
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
import re

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def main():
    releases = read(HERE / "parsed_releases.json")
    assert len(releases) == 469 and not read(HERE / "parse_receipt.json")["errors"]
    raw = []
    for release in releases:
        assert sha(release["path"]) == release["sha256"]
        # pandas/lxml extracts cells independently of the BeautifulSoup parser.
        frames = pd.read_html(StringIO(Path(release["path"]).read_text()), keep_default_na=False)
        matches = [f for f in frames if f.shape[1] >= 7 and "HONG KONG" in f.iloc[:, 0].astype(str).str.strip().values]
        assert len(matches) == 1
        table = matches[0]
        selected = table.iloc[:, 0].astype(str).str.strip().isin(["HONG KONG", "CHINA, P.R."])
        assert (table.loc[selected].iloc[:, 7:].astype(str) == "").all().all()
        table = table.iloc[:, :7]
        countries = table.iloc[:, 0].astype(str).str.strip()
        hkd = table.loc[countries == "HONG KONG"].iloc[0, 2:].to_numpy()
        cny = table.loc[countries == "CHINA, P.R."].iloc[0, 2:].to_numpy()
        assert len(hkd) == len(cny) == 5
        available_day = max(release["release_date_ny"], release["last_update_date"] or release["release_date_ny"])
        if release["archive_key"] == "20190211":
            available_day = max(available_day, "2019-03-25")
        known = str(pd.Timestamp(available_day).date() + timedelta(days=1))
        for i, column in enumerate(table.columns[2:]):
            timestamp = pd.to_datetime(f"{str(column).replace('.', '')} {release['release_date_ny'][:4]}")
            if str(timestamp.date()) >= release["release_date_ny"]:
                timestamp -= pd.DateOffset(years=1)
            day = str(timestamp.date())
            for currency in ["USD", "CNY"]:
                row = next(q for q in release["data"] if q["currency"] == currency and q["date"] == day)
                if str(hkd[i]).strip() == "ND" or (currency == "CNY" and str(cny[i]).strip() == "ND"):
                    assert row["status"] == "not_available_in_release"
                    continue
                value = float(hkd[i]) if currency == "USD" else float(hkd[i]) / float(cny[i])
                assert row["status"] == "observed_pair" and abs(row["hkd_per_unit"] - value) < 1e-12
                raw.append({"currency": currency, "date": day, "known_date": known, "value": value})
    data = pd.DataFrame(raw)
    # Scan ALL raw daily vintages, not the curated weekly list, at every old
    # native HK session. A later correction to an older day cannot backfill.
    expected = {}
    coverage = pd.read_csv(HERE / "fx_session_coverage.csv", dtype={"session": str, "observation_date": str, "known_date": str})
    failures = read(HERE / "fx_session_failures.json")
    sessions = sorted(set(coverage.session) | {r["session"] for r in failures})
    failed_keys = {(r["currency"], r["session"]) for r in failures}
    for currency in ["USD", "CNY"]:
        source = data[data.currency == currency]
        for day in sessions:
            available = source[source.known_date < day]
            assert not available.empty
            observation = available.date.max()
            latest = available[available.date == observation]
            assert np.max(latest.value) - np.min(latest.value) < 1e-12
            known = latest.known_date.min()
            if (date.fromisoformat(day) - date.fromisoformat(observation)).days > 14:
                assert (currency, day) in failed_keys
            else:
                row = coverage[(coverage.currency == currency) & (coverage.session == day)]
                assert len(row) == 1
                actual = row.iloc[0]
                assert actual.observation_date == observation and actual.known_date == known
                assert abs(actual.hkd_per_unit - latest.iloc[0].value) < 1e-12
                expected[(currency, day)] = float(actual.hkd_per_unit)
    facts = {r["event_id"]: r for r in read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/bank_event_facts.json")}
    marks = read(HERE / "native_real_bank_per_share_marks.json")
    for mark in marks:
        fact = facts[mark["dividend_id"]]
        if mark["date"] > fact["final_amount_known_date"]:
            value = float(fact["final_hkd_per_share_decimal"])
            assert mark["phase"] == "final_conversion"
        else:
            value = float(fact["declared_per_share_decimal"]) * expected[("CNY", mark["date"])]
            assert mark["phase"] == "observed_fx_estimate"
        assert abs(mark["net_hkd_per_share"] - value) < 1e-12
        assert mark["released"] == (mark["date"] > fact["pay_date"])
    first = next(r for r in releases if r["archive_key"] == "20260810")
    correction = next(r for r in releases if r["archive_key"] == "20260812")
    a = next(q for q in first["data"] if q["currency"] == "CNY" and q["date"] == "2026-08-03")
    b = next(q for q in correction["data"] if q["currency"] == "CNY" and q["date"] == "2026-08-03")
    assert a["hkd_per_unit"] != b["hkd_per_unit"]
    save(HERE / "fx_validation.json", {"status": "PASS_SOURCE_AND_PER_SHARE_ONLY", "HTML_tables_independently_read": len(releases),
        "raw_observed_currency_vintage_cells": len(raw), "session_currency_pairs_checked": len(sessions) * 2,
        "successful_pairs": len(expected), "explicit_stale_pairs": len(failures), "bank_marks_reconciled": len(marks),
        "known_after_observation_and_strictly_before_use": True,
        "full_daily_vintage_scan_equals_curated_weekly_latest": True,
        "August_2026_correction_preserved_with_two_distinct_values": {"original": a, "corrected": b},
        "new_portfolio_or_return_evidence": False})
    print("PASS", len(releases), "independent HTML tables;", len(expected), "causal session marks;", len(marks), "bank marks")


if __name__ == "__main__":
    main()
