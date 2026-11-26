"""Independent source/artifact checks; does not construct trades or returns."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd

from common import HERE, read, save, sha


def main():
    facts = read(HERE / "bank_event_facts.json")
    assert len(facts) == len({r["event_id"] for r in facts}) == 33
    assert dict(Counter(r["symbol"] for r in facts)) == {"0939.HK": 11, "1398.HK": 11, "3988.HK": 11}
    late = {r["event_id"]: r for r in facts if r["final_amount_not_usable_at_ex_open"]}
    assert len(late) == 6 and sorted(r["calendar_days_final_published_after_ex"] for r in late.values()) == [9, 9, 11, 11, 13, 14]
    assert sum(r["actual_conversion_date"] is None for r in facts) == 21
    qa = read(HERE / "page_render_receipts.json")
    assert len(qa) == len({(r["path"], r["page"]) for r in qa}) == 48
    by_page = {(r["path"], r["page"]): r for r in qa}
    for r in qa:
        assert r["visually_observed"] and r["relevant_fields_match_extraction"] and r["render_exit_code"] == 0
        assert sha(r["path"]) == r["source_sha256"] and sha(r["render_path"]) == r["render_sha256"]
    for r in facts:
        assert r["page_visual_qa"] == "PASS_SELECTED_RELEVANT_FIELDS" and r["native_input_admission"] == "NOT_ADMITTED"
        assert r["declaration_evidence_date"] < r["ex_date"] <= r["pay_date"]
        assert abs(Decimal(r["final_hkd_per_share_decimal"]) - Decimal(str(r["old_hkd_per_share"]))) < Decimal("0.000001")
        assert r["final_amount_not_usable_at_ex_open"] == (r["final_amount_known_date"] >= r["ex_date"])
        for s in r["sources"]:
            assert sha(s["local_path"]) == s["sha256"]
            for page in s.get("pages", [1]):
                assert (s["local_path"], page) in by_page
    counter = next(r for r in facts if r["event_id"] == "1398.HK:2025-07-03:dividend")
    assert counter["final_amount_known_date"] == "2025-06-27" and not counter["final_amount_not_usable_at_ex_open"]
    rows = read(HERE / "native_bank_feature_reconciliation.json")
    assert len(rows) == 33 and {r["event_id"] for r in rows} == {r["event_id"] for r in facts}
    frames = {}
    for r in rows:
        assert sha(r["source_path"]) == r["source_sha256"]
        if r["source_path"] not in frames:
            frames[r["source_path"]] = pd.read_csv(r["source_path"], index_col=0, parse_dates=True)
        f = frames[r["source_path"]]
        day = pd.Timestamp(r["event_id"].split(":")[1])
        i = f.index.get_loc(day)
        cash = f.iloc[i].total_return / f.iloc[i-1].total_return * f.iloc[i-1].close - f.iloc[i].close
        assert abs(cash - r["old_hkd_per_share"]) < 1e-8 and abs(cash - r["implied_exdate_cash"]) < 1e-12
    # Repair only auxiliary exposure metadata inherited from the v15 HSBC-only
    # flag. Freeze the original receipt; monetary faces and prior accounts stay.
    exposure_path = HERE / "native_bank_held_exposure.json"
    if not (HERE / "native_bank_held_exposure_v1.json").exists():
        (HERE / "native_bank_held_exposure_v1.json").write_bytes(exposure_path.read_bytes())
    exposure = read(HERE / "native_bank_held_exposure_v1.json")
    for r in exposure:
        for e in r["events"]:
            f = late[e["event_id"]]
            e.update(late_final_fx=True, known_date=f["final_amount_known_date"],
                     clock_evidence="v17 primary bank notice; replaces v15 HSBC-only flag")
        assert len(r["events"]) == r["held_late_bank_events"]
        assert abs(sum(e["accrued_hkd"] for e in r["events"]) - r["affected_old_claim_face_hkd"]) < 1e-7
    save(exposure_path, exposure)
    hkex = read(HERE / "hkex_discovery.json")
    assert len(hkex["stocks"]) == 11 and len(hkex["searches"]) == 35 and len(hkex["records"]) == 523
    assert all(s["complete"] for s in hkex["searches"])
    for s in hkex["stocks"]:
        assert sha(s["lookup_path"]) == s["lookup_sha256"]
    for s in hkex["searches"] + read(HERE / "hkex_additional_bank_years.json"):
        assert sha(s["path"]) == s["sha256"] and s["complete"]
    # The broad 120-result/100-displayed query is not promoted to completeness.
    partial = read(HERE / "hkex_additional_bank_discovery.json")
    assert not partial["complete"] and partial["total_records"] == 120 and partial["displayed_pdf_records"] == 100
    assert sha(partial["path"]) == partial["sha256"]
    receipts = [read(f) for f in (HERE / "sources").glob("*/receipt.json")]
    captured = [r for r in receipts if r["status"] == "captured"]
    for r in captured:
        assert sha(r["path"]) == r["sha256"] and r["http_status"] == 200
    probe = read(HERE / "native_schema_probe_v2.json")
    assert probe["schema_accepted"] == 33 and probe["correctly_failed_missing_observed_FX"] == 6
    result = {"validated_at_utc": datetime.now(timezone.utc).isoformat(), "status": "PASS",
        "existing_bank_events": 33, "primary_notice_captures": len(captured),
        "unique_primary_capture_hashes": len({r["sha256"] for r in captured}),
        "source_pages_visually_checked": 48, "feature_cash_rows_checked": 33,
        "late_final_amount_events": 6, "bank_event_dates_and_units_checked": True,
        "early_publication_counterexample_retained": counter["event_id"],
        "unreviewed_discovery_is_not_admission": True, "FX_observation_publication_clock": "UNKNOWN",
        "historical_strategy_runs": 0, "admitted_real_dividend_configs": 0,
        "corrected_returns_profit_and_win": "UNKNOWN", "native_engineering_validation": "see validation.json separately"}
    save(HERE / "source_validation.json", result)
    print(result)


if __name__ == "__main__":
    main()
