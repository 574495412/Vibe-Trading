"""Check foreign dividend source contracts through the native per-share owner.

No independent account simulator, signals, returns, backtest or bench is used.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    protected = read(HERE / "initial_state.json")["protected_hashes"]
    for path, digest in protected.items():
        assert sha(path) == digest, path
    searches = read(HERE / "additional_discovery.json")
    assert len(searches) == 10 and all(s.get("complete") for s in searches)
    for s in searches:
        assert sha(s["path"]) == s["sha256"]
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == 50
    qa = {}
    for r in pages:
        assert r["visually_observed"] and r["relevant_fields_match_extraction"]
        assert sha(r["path"]) == r["source_sha256"] and sha(r["render_path"]) == r["render_sha256"]
        qa[(str(Path(r["path"]).resolve()), r["page"])] = r
    drafts = read(HERE / "draft_event_facts.json")
    assert len(drafts) == len({f["event_id"] for f in drafts}) == 18
    fx_dir = HERE.parent / "crypto_equity_dividend_fx_20261110_v18"
    meta = read(fx_dir / "fx_source_admission.json")
    assert sha(meta["source_HK_session_axis_path"]) == meta["session_axis_sha256"]
    sessions = pd.read_csv(meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    assert sessions == sorted(set(sessions)) and sessions[-1] == "2026-09-30"
    prior = HERE.parent / "crypto_equity_dividend_narratives_20261110_v20"
    catalog = {e["event_id"]: e for e in read(prior / "remaining_event_inventory.json")}
    eligible = []
    for original in drafts:
        f = deepcopy(original)
        assert Decimal(f["final_hkd_per_share_decimal"]) == Decimal(str(catalog[f["event_id"]]["amount"]))
        assert f["announcement_date"] < f["ex_date"] <= f["pay_date"] and f["payment_notice_date"] <= f["pay_date"]
        for s in f["sources"]:
            assert sha(s["path"]) == s["sha256"]
            for page in s["pages"]:
                assert f["event_id"] in qa[(str(Path(s["path"]).resolve()), page)]["event_ids"]
            if "release_time_hk" in s:
                assert s["known_date"] == s["release_time_hk"][:10]
        assert f["sources"][0]["known_date"] == f["announcement_date"]
        if f["symbol"] == "0005.HK":
            assert f["actual_conversion_date"] <= f["final_amount_known_date"]
            assert f["sources"][1]["known_date"] == f["final_amount_known_date"]
            f["ex_date_evidence_class"] = "ISSUER_EXPLICIT_EX_DATE"
            f["pay_date_basis"] = "issuer stated ordinary-share cash payable date; not broker credit"
        else:
            assert f["actual_conversion_date"] is None
            assert f["sources"][0]["known_date"] == f["final_amount_known_date"]
            register = f["registration_date"]
            assert sessions[sessions.index(register)-1] == f["ex_date"]
            assert register[5:7] in {"04", "05", "06", "09"}
            f["ex_date_evidence_class"] = "CONDITIONAL_ORDINARY_T2_RECONSTRUCTION_VENDOR_CROSSCHECKED"
            f["ex_date_reconstruction_limit"] = "Issuer deadline and frozen actual sessions; archived E/F sections labelled July 2016; not direct issuer ex-date. No holiday-eve settlement exception or weather revision is inferred. First historical publication timestamp of guide compilation remains UNKNOWN."
            f["pay_date_basis"] = "issuer indicative H-share cash payable date and receiving-agent cheque distribution; not broker credit"
        if "components" in f:
            assert sum(Decimal(c["declared_decimal"]) for c in f["components"]) == Decimal(f["declared_per_share_decimal"])
            assert sum(Decimal(c["final_hkd_decimal"]) for c in f["components"]) == Decimal(f["final_hkd_per_share_decimal"])
        f.update(visual_qa="PASS_ALL_SELECTED_RELEVANT_PAGES", native_admission="CONDITIONAL_INPUT_ELIGIBLE_FOR_NATIVE_PER_SHARE_PROBE_ONLY",
                 final_amount_not_usable_at_ex_open=f["final_amount_known_date"] >= f["ex_date"],
                 actual_broker_credit_and_tax_identity="UNKNOWN", pay_date_is_broker_credit_evidence=False,
                 source_scenario_conditions=["Cash distribution proceeds on issuer stated/indicative schedule", "Gross 0% withholding probe; actual investor tax, Connect/nominee and broker timing UNKNOWN", "No scrip, ADR or other currency election"])
        eligible.append(f)
    assert Counter(f["symbol"] for f in eligible) == {"0005.HK": 10, "2318.HK": 8}
    assert Counter(f["symbol"] for f in eligible if f["final_amount_not_usable_at_ex_open"]) == {"0005.HK": 10}
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.engines.timed_dividends import TimedDividends
    fx = read(fx_dir / "weekly_fx_observations.json")
    independent = pd.read_csv(fx_dir / "fx_session_coverage.csv")
    quotes = {(r.currency, r.session): r for r in independent.itertuples(index=False)}
    assert read(fx_dir / "fx_validation.json")["full_daily_vintage_scan_equals_curated_weekly_latest"]
    configs, marks, summaries = [], [], []
    for f in eligible:
        urls = "; ".join(s["url"] for s in f["sources"])
        event = {"kind": "dividend", "dividend_id": f["event_id"], "symbol": f["symbol"], "date": f["ex_date"],
                 "announcement_date": f["announcement_date"], "declared_currency": f["declared_currency"],
                 "declared_amount": float(f["declared_per_share_decimal"]), "source": urls, "withholding_rate": 0.0,
                 "tax_source": "Explicit gross source-contract probe; actual investor and broker withholding UNKNOWN",
                 "pay_date": f["pay_date"], "pay_notice_date": f["payment_notice_date"], "pay_source": urls,
                 "final_hkd_amount": float(f["final_hkd_per_share_decimal"]), "conversion_date": f["actual_conversion_date"],
                 "conversion_known_date": f["final_amount_known_date"], "conversion_source": urls}
        book = TimedDividends([event], fx, max_age_days=14)
        release = next(d for d in sessions if d > f["pay_date"])
        event_marks = []
        for day in [d for d in sessions if f["ex_date"] <= d <= release]:
            mark = book.mark(f["event_id"], day)
            if f["final_amount_known_date"] < day:
                expected = float(Decimal(f["final_hkd_per_share_decimal"]))
                assert mark["phase"] == "final_conversion"
                assert mark["conversion_date"] == f["actual_conversion_date"]
            else:
                q = quotes[(f["declared_currency"], day)]
                assert q.known_date < day and (date.fromisoformat(day)-date.fromisoformat(q.observation_date)).days <= 14
                expected = float(Decimal(f["declared_per_share_decimal"])) * q.hkd_per_unit
                assert mark["phase"] == "observed_fx_estimate" and mark["fx_date"] == q.observation_date
                assert mark["fx_known_date"] == q.known_date
            assert abs(mark["net_hkd_per_share"]-expected) < 1e-12
            assert mark["released"] == (day > f["pay_date"] and day > f["payment_notice_date"] and day > f["final_amount_known_date"])
            event_marks.append(mark)
            marks.append(mark)
        assert event_marks[0]["date"] == f["ex_date"] and not event_marks[0]["released"]
        assert event_marks[-1]["released"] and all(not m["released"] for m in event_marks[:-1])
        configs.append({"event_id": f["event_id"], "technical_config": event, "evidence_class": f["ex_date_evidence_class"], "pay_date_basis": f["pay_date_basis"]})
        summaries.append({"event_id": f["event_id"], "mark_rows": len(event_marks), "phases": dict(Counter(m["phase"] for m in event_marks)),
                          "issuer_proxy_release_session": release, "actual_broker_credit": "UNKNOWN"})
    previous_facts = []
    for directory, name in [("crypto_equity_dividend_sources_20261110_v17", "bank_event_facts.json"),
                            ("crypto_equity_dividend_completion_20261110_v19", "eligible_source_event_facts.json"),
                            ("crypto_equity_dividend_narratives_20261110_v20", "eligible_source_event_facts.json")]:
        previous_facts += read(HERE.parent / directory / name)
    old_ids = {f["event_id"] for f in previous_facts}
    assert len(old_ids) == 156 and not old_ids.intersection(f["event_id"] for f in eligible)
    all_facts = previous_facts + eligible
    missing = [e for e in catalog.values() if e["event_id"] not in {f["event_id"] for f in eligible}]
    assert len(all_facts) == 174 and len(missing) == 2
    save(HERE / "eligible_source_event_facts.json", eligible)
    save(HERE / "native_source_configs.json", configs)
    save(HERE / "native_per_share_marks.json", marks)
    save(HERE / "remaining_event_inventory.json", missing)
    save(HERE / "source_contract_protocol.json", {"native_owner": "Vibe-Trading 0.1.18 local extension TimedDividends; not upstream or account evidence",
         "native_owner_hash": sha(ROOT / "agent/backtest/engines/timed_dividends.py"), "scope": "conditional source contracts and native per-share checks only",
         "input_hashes": {str(HERE / name): sha(HERE / name) for name in ["initial_state.json", "draft_event_facts.json", "page_render_receipts.json", "additional_discovery.json"]},
         "session_axis_path": meta["source_HK_session_axis_path"], "session_axis_sha256": meta["session_axis_sha256"],
         "max_fx_age_days": 14, "reused_v18_FX_validation": str(fx_dir / "fx_validation.json"), "new_FX_raw_validation_run": False,
         "protected_hashes_verified": len(protected), "no_accounts_signals_backtests_or_benches": True})
    result = {"status": "PASS_CONDITIONAL_SOURCE_CONTRACTS_AND_NATIVE_PER_SHARE_ONLY", "new_events": len(eligible),
         "new_by_symbol": dict(Counter(f["symbol"] for f in eligible)), "new_ex_date_evidence_classes": dict(Counter(f["ex_date_evidence_class"] for f in eligible)),
         "new_late_final_events": 10, "new_actual_forward_conversion_dates": 10, "new_actual_conversion_dates_not_disclosed": 8,
         "visually_verified_relevant_pages": 50, "native_per_share_rows_reconciled": len(marks), "per_event": summaries,
         "cumulative_conditional_source_contracts": len(all_facts), "remaining_of_176": len(missing),
         "cumulative_late_final_event_ids": [f["event_id"] for f in all_facts if f["final_amount_not_usable_at_ex_open"]],
         "whole_universe_admission": "NOT_ADMITTED", "new_accounts_backtests_benches_candidates": 0, "new_engine_test_run": False,
         "corrected_profit_return_campaign_win": "UNKNOWN", "independent_strategy_validation": False,
         "no_orders_deployment_or_services_changed": True}
    assert len(result["cumulative_late_final_event_ids"]) == 40
    save(HERE / "source_contract_validation.json", result)
    print({k: result[k] for k in ["new_events", "native_per_share_rows_reconciled", "cumulative_conditional_source_contracts", "remaining_of_176"]})


if __name__ == "__main__":
    main()
