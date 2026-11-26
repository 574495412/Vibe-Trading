"""Prepare conditional source contracts and check the native per-share owner.

No research account, signal, return series, hypothesis, backtest or bench is
created here. Reconstructed dates and issuer-payment assumptions stay visible.
"""
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    prior = HERE.parent / "crypto_equity_dividend_completion_20261110_v19"
    protected = read(HERE / "source_plan.json")["protected_hashes"]
    for path, digest in protected.items():
        assert sha(path) == digest, path
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == 79
    qa = {}
    for row in pages:
        assert row["visually_observed"] and row["relevant_fields_match_extraction"]
        assert sha(row["path"]) == row["source_sha256"]
        assert sha(row["render_path"]) == row["render_sha256"]
        qa[(str(Path(row["path"]).resolve()), row["page"])] = row
    axis_meta = read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")
    assert sha(axis_meta["source_HK_session_axis_path"]) == axis_meta["session_axis_sha256"]
    sessions = pd.read_csv(axis_meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    assert sessions == sorted(set(sessions)) and sessions[-1] == "2026-09-30"
    catalog = {e["event_id"]: e for e in read(prior / "remaining_event_inventory.json")}
    drafts = read(HERE / "draft_event_facts.json")
    assert len(drafts) == len({f["event_id"] for f in drafts}) == 33
    eligible = []
    for draft in drafts:
        fact = deepcopy(draft)
        assert fact["declared_currency"] == "HKD"
        amount = Decimal(fact["declared_per_share_decimal"])
        assert amount == Decimal(fact["final_hkd_per_share_decimal"]) == Decimal(str(catalog[fact["event_id"]]["amount"]))
        assert fact["announcement_date"] == fact["final_amount_known_date"] < fact["ex_date"]
        assert fact["payment_notice_date"] < fact["ex_date"] <= fact["pay_date"]
        if "components" in fact:
            assert sum(Decimal(c["HKD_per_share_decimal"]) for c in fact["components"]) == amount
        for source in fact["sources"]:
            assert sha(source["path"]) == source["sha256"]
            for page in source["pages"]:
                assert fact["event_id"] in qa[(str(Path(source["path"]).resolve()), page)]["event_ids"]
            if "release_time_hk" in source:
                assert source["release_time_hk"][:10] == fact["announcement_date"]
        reconstructed = not fact["ex_date_basis"].startswith("issuer explicit")
        if reconstructed:
            register = fact["registration_date"]
            assert register in sessions and sessions[sessions.index(register)-1] == fact["ex_date"]
            assert any("guide_2016_sections" in s["path"] for s in fact["sources"])
            # Ordinary T+2 only: no Christmas/New-Year/Lunar-New-Year
            # non-settlement eve or issuer weather revision is reconstructed.
            assert register[5:7] in {"05", "06", "08", "09"}
            fact["ex_date_evidence_class"] = "CONDITIONAL_ORDINARY_T2_RECONSTRUCTION_VENDOR_CROSSCHECKED"
            fact["reconstruction_review"] = "Issuer last-registration deadline visually checked; preceding actual frozen HK session agrees with vendor event; archived Section E/F labelled July 2016 supports ordinary rule. Compilation capture is not proof of its first historical publication timestamp."
        else:
            fact["ex_date_evidence_class"] = "ISSUER_EXPLICIT_EX_DATE"
        if fact["symbol"] == "0941.HK":
            fact["pay_date_basis"] = "issuer on-or-about payment date; scenario date, not actual broker credit"
        fact["pay_date_is_broker_credit_evidence"] = False
        fact["source_scenario_conditions"] = [
            "Announced cash dividend proceeds as proposed; any shareholder approval is assumed, not independently proved by this source subset",
            "Issuer stated payment date, on-or-about date or cash-warrant dispatch date is a conditional proxy; actual broker credit is UNKNOWN",
            "Gross per-share probe only; actual investor tax identity, nominee/Connect treatment and withholding are UNKNOWN",
        ]
        fact["visual_qa"] = "PASS_ALL_SELECTED_RELEVANT_PAGES"
        fact["native_admission"] = "CONDITIONAL_INPUT_ELIGIBLE_FOR_NATIVE_PER_SHARE_PROBE_ONLY"
        fact["final_amount_not_usable_at_ex_open"] = False
        eligible.append(fact)
    assert Counter(f["ex_date_evidence_class"] for f in eligible) == {
        "CONDITIONAL_ORDINARY_T2_RECONSTRUCTION_VENDOR_CROSSCHECKED": 23,
        "ISSUER_EXPLICIT_EX_DATE": 10,
    }
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.engines.timed_dividends import TimedDividends
    configs, marks, summaries = [], [], []
    for fact in eligible:
        urls = "; ".join(s["url"] for s in fact["sources"])
        event = {"kind": "dividend", "dividend_id": fact["event_id"], "symbol": fact["symbol"],
                 "date": fact["ex_date"], "announcement_date": fact["announcement_date"],
                 "declared_currency": "HKD", "declared_amount": float(fact["declared_per_share_decimal"]),
                 "source": urls, "withholding_rate": 0.0,
                 "tax_source": "Explicit gross source-contract probe; actual investor/broker withholding UNKNOWN",
                 "pay_date": fact["pay_date"], "pay_notice_date": fact["payment_notice_date"], "pay_source": urls}
        book = TimedDividends([event], [], max_age_days=14)
        release = next(d for d in sessions if d > fact["pay_date"])
        days = [d for d in sessions if fact["ex_date"] <= d <= release]
        event_marks = []
        for day in days:
            mark = book.mark(fact["event_id"], day)
            assert mark["phase"] == "declared_hkd"
            assert abs(mark["net_hkd_per_share"] - float(Decimal(fact["declared_per_share_decimal"]))) < 1e-12
            assert mark["released"] == (day > fact["pay_date"] and day > fact["payment_notice_date"])
            marks.append(mark)
            event_marks.append(mark)
        assert event_marks[0]["date"] == fact["ex_date"] and not event_marks[0]["released"]
        assert event_marks[-1]["released"] and all(not m["released"] for m in event_marks[:-1])
        configs.append({"event_id": fact["event_id"], "evidence_class": fact["ex_date_evidence_class"],
                        "pay_date_basis": fact["pay_date_basis"], "technical_config": event})
        summaries.append({"event_id": fact["event_id"], "mark_rows": len(event_marks),
                          "issuer_proxy_release_session": release, "actual_broker_credit": "UNKNOWN"})
    old = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/bank_event_facts.json")
    old += read(prior / "eligible_source_event_facts.json")
    union = {f["event_id"]: f for f in old}
    assert len(union) == 123 and not set(union).intersection(f["event_id"] for f in eligible)
    union.update({f["event_id"]: f for f in eligible})
    missing = [e for e in read(prior / "remaining_event_inventory.json") if e["event_id"] not in union]
    assert len(union) == 156 and len(missing) == 20
    save(HERE / "eligible_source_event_facts.json", eligible)
    save(HERE / "native_source_configs.json", configs)
    save(HERE / "native_per_share_marks.json", marks)
    save(HERE / "remaining_event_inventory.json", missing)
    save(HERE / "source_contract_protocol.json", {"native_owner": "Vibe-Trading 0.1.18 local extension TimedDividends; not upstream",
         "scope": "conditional source preparation and native per-share checks, not account or strategy evidence",
         "input_hashes": {str(HERE / name): sha(HERE / name) for name in ["draft_event_facts.json", "page_render_receipts.json", "source_plan.json"]},
         "native_owner_hash": sha(ROOT / "agent/backtest/engines/timed_dividends.py"),
         "session_axis_path": axis_meta["source_HK_session_axis_path"], "session_axis_sha256": axis_meta["session_axis_sha256"],
         "reconstructed_dates_are_conditional": True, "actual_credit_tax_and_AGM_approval_not_proved": True,
         "native_max_fx_age_days_unused_for_HKD": 14, "frozen_hashes_verified": len(protected)})
    result = {"status": "PASS_CONDITIONAL_SOURCE_CONTRACTS_AND_NATIVE_PER_SHARE_ONLY", "new_events": len(eligible),
         "new_by_symbol": dict(Counter(f["symbol"] for f in eligible)),
         "new_ex_date_evidence_classes": dict(Counter(f["ex_date_evidence_class"] for f in eligible)),
         "new_pay_date_bases": dict(Counter(f["pay_date_basis"] for f in eligible)),
         "visually_verified_relevant_pages": len(pages), "native_per_share_rows_reconciled": len(marks), "per_event": summaries,
         "cumulative_conditional_source_contracts": len(union), "remaining_of_176": len(missing),
         "whole_universe_admission": "NOT_ADMITTED", "protected_hashes_verified": len(protected),
         "new_accounts_backtests_benches_candidates": 0, "new_engine_test_run": False,
         "corrected_profit_return_campaign_win": "UNKNOWN", "independent_strategy_validation": False,
         "no_orders_deployment_or_services_changed": True}
    save(HERE / "source_contract_validation.json", result)
    print({k: result[k] for k in ["new_events", "native_per_share_rows_reconciled", "cumulative_conditional_source_contracts", "remaining_of_176"]})


if __name__ == "__main__":
    main()
