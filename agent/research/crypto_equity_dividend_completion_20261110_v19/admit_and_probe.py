"""Validate source contracts through the owning native per-share module.

This prepares inputs and diagnoses clocks. It creates no account, signals,
hypothesis, backtest, bench result, profit series or deployment candidate.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from pathlib import Path
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    previous = HERE.parent / "crypto_equity_dividend_fx_20261110_v18"
    closed = read(previous / "completion.json")
    protected = {**closed["frozen_hashes"], **closed["evidence_hashes"],
                 str(previous / "completion.json"): sha(previous / "completion.json")}
    for path, digest in protected.items():
        assert sha(path) == digest, path
    assert not read(HERE / "form_parse_receipt.json")["errors"]
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == 139
    qa = {}
    for row in pages:
        assert row["visually_observed"] and row["relevant_fields_match_extraction"], row
        assert sha(row["path"]) == row["source_sha256"]
        assert sha(row["render_path"]) == row["render_sha256"]
        qa[(str(Path(row["path"]).resolve()), row["page"])] = row
    facts = read(HERE / "draft_event_facts.json")
    assert len(facts) == 91 and len({f["event_id"] for f in facts}) == len(facts)
    catalog = {e["event_id"]: e for e in read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json")}
    eligible, pending = [], []
    for original in facts:
        fact = deepcopy(original)
        for source in fact["sources"]:
            assert sha(source["path"]) == source["sha256"]
            for page in source["pages"]:
                row = qa[(str(Path(source["path"]).resolve()), page)]
                assert fact["event_id"] in row["event_ids"]
            if "release_time_hk" in source:
                assert source["known_date"] == max(source["release_time_hk"][:10], source["document_date"])
        assert abs(float(fact["final_hkd_per_share_decimal"]) - catalog[fact["event_id"]]["amount"]) < 1e-6
        fact["visual_qa"] = "PASS_ALL_SELECTED_RELEVANT_PAGES"
        fact["final_amount_not_usable_at_ex_open"] = fact["final_amount_known_date"] >= fact["ex_date"]
        if fact["announcement_date"] >= fact["ex_date"]:
            fact["native_admission"] = "PENDING_INDEPENDENT_PUBLICATION_CLOCK"
            pending.append(fact)
            continue
        assert fact["payment_notice_date"] <= fact["pay_date"] and fact["ex_date"] <= fact["pay_date"]
        fact["native_admission"] = "ELIGIBLE_FOR_NATIVE_SOURCE_CONTRACT_PROBE_ONLY"
        eligible.append(fact)
    assert len(eligible) == 90 and len(pending) == 1
    assert pending[0]["event_id"] == "2800.HK:2025-04-29:dividend"

    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.engines.timed_dividends import TimedDividends
    fx = read(previous / "weekly_fx_observations.json")
    axis_meta = read(previous / "fx_source_admission.json")
    assert sha(axis_meta["source_HK_session_axis_path"]) == axis_meta["session_axis_sha256"]
    sessions = pd.read_csv(axis_meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    assert sessions == sorted(set(sessions)) and sessions[-1] == "2026-09-30"
    # Reuse the previous independently checked raw-vintage reconciliation;
    # do not call its 469-table validation a new validation run.
    independent_fx = pd.read_csv(previous / "fx_session_coverage.csv")
    fx_lookup = {(r.currency, r.session): r for r in independent_fx.itertuples(index=False)}
    assert read(previous / "fx_validation.json")["full_daily_vintage_scan_equals_curated_weekly_latest"]
    configs, marks, summaries = [], [], []
    for fact in eligible:
        event = {"kind": "dividend", "dividend_id": fact["event_id"], "symbol": fact["symbol"],
                 "date": fact["ex_date"], "announcement_date": fact["announcement_date"],
                 "declared_currency": fact["declared_currency"], "declared_amount": float(fact["declared_per_share_decimal"]),
                 "source": "; ".join(s["url"] for s in fact["sources"]),
                 "withholding_rate": 0.0,
                 "tax_source": "Explicit gross source-contract probe; actual user tax identity and broker withholding UNKNOWN",
                 "pay_date": fact["pay_date"], "pay_notice_date": fact["payment_notice_date"],
                 "pay_source": "; ".join(s["url"] for s in fact["sources"])}
        if event["declared_currency"] != "HKD":
            event.update(final_hkd_amount=float(fact["final_hkd_per_share_decimal"]),
                         conversion_date=fact["actual_conversion_date"],
                         conversion_known_date=fact["final_amount_known_date"], conversion_source=event["source"])
        book = TimedDividends([event], fx, max_age_days=14)
        days = [d for d in sessions if d >= event["date"]]
        after_pay = next((d for d in days if d > event["pay_date"]), None)
        if after_pay:
            days = [d for d in days if d <= after_pay]
        event_marks = []
        for day in days:
            mark = book.mark(event["dividend_id"], day)
            if event["declared_currency"] == "HKD":
                expected = float(fact["declared_per_share_decimal"])
                assert mark["phase"] == "declared_hkd"
            elif fact["final_amount_known_date"] < day:
                expected = float(fact["final_hkd_per_share_decimal"])
                assert mark["phase"] == "final_conversion"
            else:
                quote = fx_lookup[(fact["declared_currency"], day)]
                assert quote.known_date < day and (date.fromisoformat(day) - date.fromisoformat(quote.observation_date)).days <= 14
                expected = float(fact["declared_per_share_decimal"]) * quote.hkd_per_unit
                assert mark["phase"] == "observed_fx_estimate"
                assert mark["fx_date"] == quote.observation_date and mark["fx_known_date"] == quote.known_date
            assert abs(mark["net_hkd_per_share"] - expected) < 1e-12
            assert mark["released"] == (day > fact["pay_date"] and day > fact["payment_notice_date"])
            event_marks.append(mark)
            marks.append(mark)
        assert event_marks and event_marks[0]["date"] == event["date"]
        assert bool(after_pay) == event_marks[-1]["released"]
        configs.append({"event_id": fact["event_id"], "technical_config": event})
        summaries.append({"event_id": fact["event_id"], "mark_rows": len(event_marks),
                          "phases": dict(Counter(m["phase"] for m in event_marks)),
                          "first_final_usable_session": next((m["date"] for m in event_marks if m["phase"] in {"declared_hkd", "final_conversion"}), None),
                          "issuer_date_release_session": after_pay,
                          "cash_release_status": "PROBED" if after_pay else "OUTSIDE_FROZEN_SESSION_AXIS",
                          "last_observed_session": event_marks[-1]["date"]})
    old = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/bank_event_facts.json")
    union = {f["event_id"]: f for f in old}
    assert not set(union).intersection(f["event_id"] for f in eligible)
    union.update({f["event_id"]: f for f in eligible})
    missing = [e for key, e in catalog.items() if key not in union]
    assert len(union) == 123 and len(missing) == 53 and len(catalog) == 176
    sources = [f for f in (HERE / "sources").rglob("original.pdf")]
    save(HERE / "source_contract_protocol.json", {"scope": "source input preparation and native per-share validation only",
         "native_owner": "Vibe-Trading 0.1.18 local extension TimedDividends; not upstream or full-account evidence",
         "max_fx_age_calendar_days": 14, "FX_policy_reused_without_return_optimization": True,
         "session_cutoff": sessions[-1], "actual_broker_credit_and_tax_identity": "UNKNOWN",
         "protected_hashes": protected, "input_hashes": {str(p): sha(p) for p in [HERE / "draft_event_facts.json", HERE / "page_render_receipts.json"] + sources},
         "new_engine_tests_or_backtests": 0, "inherited_native_test_receipt_is_not_new_run": True})
    save(HERE / "eligible_source_event_facts.json", eligible)
    save(HERE / "pending_source_event_facts.json", pending)
    save(HERE / "native_source_configs.json", configs)
    save(HERE / "native_per_share_marks.json", marks)
    save(HERE / "remaining_event_inventory.json", missing)
    save(HERE / "source_contract_validation.json", {"status": "PASS_SOURCE_CONTRACTS_AND_NATIVE_PER_SHARE_ONLY",
         "raw_PDF_captures": len(sources), "unique_raw_PDF_sha256": len({sha(s) for s in sources}),
         "visually_verified_relevant_pages": len(pages), "draft_events": len(facts), "eligible_events": len(eligible),
         "eligible_by_symbol": dict(Counter(f["symbol"] for f in eligible)),
         "eligible_by_currency": dict(Counter(f["declared_currency"] for f in eligible)),
         "final_amount_not_usable_at_ex_open": dict(Counter(f["symbol"] for f in eligible if f["final_amount_not_usable_at_ex_open"])),
         "native_per_share_rows_reconciled": len(marks), "per_event": summaries,
         "publication_clock_pending_events": len(pending), "cumulative_bank_and_current_source_contracts": len(union),
         "remaining_of_176": len(missing), "whole_universe_admission": "NOT_ADMITTED",
         "reused_FX_raw_vintage_validation": str(previous / "fx_validation.json"),
         "new_FX_raw_vintage_validation_run": False, "protected_hashes_verified": len(protected),
         "new_accounts_backtests_benches_candidates": 0, "corrected_profit_return_campaign_win": "UNKNOWN",
         "independent_validation": False, "no_orders_deployment_or_services_changed": True})
    print({"eligible": len(eligible), "native_per_share_rows": len(marks), "cumulative": len(union),
           "remaining": len(missing), "cash_release_outside_axis": [s["event_id"] for s in summaries if s["issuer_date_release_session"] is None]})


if __name__ == "__main__":
    main()
