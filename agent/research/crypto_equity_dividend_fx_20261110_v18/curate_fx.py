"""Admit only causally available weekly latest observations, retaining vintages."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
import sys

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    assert read(HERE / "parse_receipt.json")["errors"] == []
    releases = read(HERE / "parsed_releases.json")
    candidates, skipped = [], []
    for r in releases:
        known = max(r["release_date_ny"], r["last_update_date"] or r["release_date_ny"])
        # The 2019-03-21 notice explicitly says corrected on March 25; the
        # February 11 URL cannot justify using its current contents in February.
        if r["archive_key"] == "20190211":
            known = max(known, "2019-03-25")
        known_hk = (date.fromisoformat(known) + timedelta(days=1)).isoformat()
        for currency in ["USD", "CNY"]:
            observed = [q for q in r["data"] if q["currency"] == currency and q["status"] == "observed_pair"]
            if not observed:
                skipped.append({"archive_key": r["archive_key"], "currency": currency, "reason": "no observed pair"})
                continue
            q = max(observed, key=lambda q: q["date"])
            candidates.append({**q, "known_date": known_hk, "source": r["url"],
                "source_path": r["path"], "source_sha256": r["sha256"], "archive_key": r["archive_key"],
                "release_date_ny": r["release_date_ny"], "last_update_date": r["last_update_date"],
                "knowledge_date_basis": "after entire NY release/update date, following HK calendar date; native usable strictly later"})
    grouped = defaultdict(list)
    for q in candidates:
        grouped[(q["currency"], q["date"])].append(q)
    conflicts = {str(k): v for k, v in grouped.items() if len({q["hkd_per_unit_decimal"] for q in v}) > 1}
    assert not conflicts, "latest-observation revisions need explicit native revision support; do not backfill"
    deduplicated = [min(group, key=lambda q: (q["known_date"], q["release_date_ny"], q["archive_key"])) for group in grouped.values()]
    admitted, dominated = [], []
    for currency in ["USD", "CNY"]:
        latest = ""
        for q in sorted((q for q in deduplicated if q["currency"] == currency), key=lambda q: (q["known_date"], q["date"])):
            if q["date"] <= latest:
                # An older observation first evidenced after a newer quote
                # cannot be selected by the declared latest-known estimator.
                dominated.append(q)
            else:
                admitted.append(q)
                latest = q["date"]
    admitted.sort(key=lambda q: (q["currency"], q["date"]))
    save(HERE / "weekly_fx_observations.json", admitted)
    save(HERE / "weekly_fx_selection.json", {"latest_candidates": len(candidates), "unique_currency_observation_keys": len(grouped),
        "same_value_duplicate_keys": sum(len(v) > 1 for v in grouped.values()), "latest_value_conflicts": conflicts,
        "unselectable_late_older_observations": dominated, "no_observed_pair": skipped,
        "admitted_weekly_quotes": len(admitted), "raw_daily_vintages_retained_separately": True})
    # Characterize availability on actual old input sessions without inventing
    # any rates; prospective stale sessions remain failures, not forward fills.
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.engines.timed_dividends import TimedDividends
    old = HERE.parent / "crypto_equity_rank_buffer_20261110_v14"
    parent = next(r for r in read(old / "results.json")["accounts"] if r["key"] == "HK_full_off_standard_gross")
    bridge = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())
    path = next(s["path"] for s in bridge["sources"] if s["symbol"] == "0939.HK")
    sessions = pd.read_csv(path, index_col=0, parse_dates=True).index
    book = TimedDividends([], admitted, max_age_days=read(HERE / "source_plan.json")["max_fx_age_calendar_days"])
    coverage, failures = [], []
    for currency in ["USD", "CNY"]:
        for timestamp in sessions:
            day = str(timestamp.date())
            try:
                q = book.fx(currency, day)
                coverage.append({"currency": currency, "session": day, "observation_date": q["date"],
                    "known_date": q["known_date"], "age_days": (timestamp.date()-date.fromisoformat(q["date"])).days,
                    "hkd_per_unit": q["hkd_per_unit"], "source": q["source"]})
            except ValueError as exc:
                failures.append({"currency": currency, "session": day, "error": str(exc)})
    pd.DataFrame(coverage).to_csv(HERE / "fx_session_coverage.csv", index=False)
    save(HERE / "fx_session_failures.json", failures)
    facts = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/native_schema_probe_v2.json")["rows"]
    marks, per_event = [], []
    for fact in facts:
        event = fact["technical_config"]
        bank = TimedDividends([event], admitted, max_age_days=14)
        dates = sessions[sessions >= event["date"]]
        stop = dates.searchsorted(pd.Timestamp(event["pay_date"]), side="right")
        dates = dates[:stop+1]
        event_rows = []
        for timestamp in dates:
            mark = bank.mark(event["dividend_id"], str(timestamp.date()))
            marks.append(mark)
            event_rows.append(mark)
        assert event_rows and event_rows[-1]["released"]
        per_event.append({"event_id": event["dividend_id"], "mark_rows": len(event_rows),
            "FX_estimate_rows": sum(m["phase"] == "observed_fx_estimate" for m in event_rows),
            "first_final_usable_session": next(m["date"] for m in event_rows if m["phase"] == "final_conversion"),
            "issuer_date_release_session": event_rows[-1]["date"]})
    save(HERE / "native_real_bank_per_share_marks.json", marks)
    save(HERE / "fx_source_admission.json", {"scope": "weekly latest NY buying-rate valuation proxy; not an FX execution or HK closing quote",
        "daily_release_pages": len(releases), "raw_daily_currency_vintage_rows": sum(len(r["data"]) for r in releases),
        "weekly_observations": len(admitted), "session_successes": len(coverage), "session_failures": len(failures),
        "failure_dates_must_remain_explicit": True, "source_HK_session_axis_path": path, "session_axis_sha256": sha(path),
        "real_bank_events_marked": len(per_event), "real_bank_mark_rows": len(marks), "events": per_event,
        "whole_176_dividend_universe_admission": "NOT_ADMITTED", "accounts_or_returns": 0})
    print({"releases": len(releases), "weekly_quotes": len(admitted), "stale_or_missing_session_currency_pairs": len(failures),
           "bank_events": len(per_event), "per_share_mark_rows": len(marks)})


if __name__ == "__main__":
    main()
