"""Resolve the final two source contracts and consolidate the 176-event input."""
from copy import deepcopy
from pathlib import Path
import sys

import pandas as pd

from common import HERE, ROOT, read, save, sha


def main():
    for path, digest in read(HERE / "initial_state.json")["protected_hashes"].items():
        assert sha(path) == digest, path
    qa = {}
    pages = read(HERE / "page_render_receipts.json")
    assert len(pages) == 5
    for row in pages:
        assert row["visually_observed"] and row["relevant_fields_match_extraction"]
        assert sha(row["path"]) == row["source_sha256"] and sha(row["render_path"]) == row["render_sha256"]
        qa[(str(Path(row["path"]).resolve()), row["page"])] = row
    listing = read(HERE / "fund_listing_all_formats.json")
    assert sha(listing["source_path"]) == listing["source_sha256"] and listing["complete_all_formats"]
    closure = read(HERE / "market_closure_evidence.json")
    assert sha(closure["path"]) == closure["sha256"] and closure["issuer_revision_to_September_4_is_not_claimed"]
    fx_meta = read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")
    assert sha(fx_meta["source_HK_session_axis_path"]) == fx_meta["session_axis_sha256"]
    sessions = pd.read_csv(fx_meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.engines.timed_dividends import TimedDividends
    facts, configs, marks = [], [], []
    for original in read(HERE / "draft_event_facts.json"):
        f = deepcopy(original)
        for s in f["sources"]:
            assert sha(s["path"]) == s["sha256"] and s["known_date"] == s["release_time_hk"][:10]
            for page in s["pages"]:
                assert f["event_id"] in qa[(str(Path(s["path"]).resolve()), page)]["event_ids"]
        assert next(d for d in sessions if d >= f["ex_date"]) == f["first_observed_processing_session"]
        f.update(visual_qa="PASS_ALL_SELECTED_RELEVANT_PAGES", native_admission="CONDITIONAL_INPUT_ELIGIBLE_FOR_NATIVE_PER_SHARE_PROBE_ONLY",
                 final_amount_not_usable_at_ex_open=False, pay_date_is_broker_credit_evidence=False,
                 ex_date_evidence_class="ISSUER_EXPLICIT_CONTRACTUAL_EX_DATE",
                 source_scenario_conditions=["Issuer payment schedule as cash scenario; actual broker credit and user withholding UNKNOWN", "HKD counter; no other currency or unit/share election"])
        urls = "; ".join(s["url"] for s in f["sources"])
        event = {"kind": "dividend", "dividend_id": f["event_id"], "symbol": f["symbol"], "date": f["ex_date"],
                 "announcement_date": f["announcement_date"], "declared_currency": "HKD", "declared_amount": float(f["declared_per_share_decimal"]),
                 "source": urls, "withholding_rate": 0.0, "tax_source": "Explicit gross source probe; actual investor/nominee/Connect tax and broker timing UNKNOWN",
                 "pay_date": f["pay_date"], "pay_notice_date": f["payment_notice_date"], "pay_source": urls}
        book = TimedDividends([event], [])
        release = next(d for d in sessions if d > f["pay_date"])
        event_marks = []
        for day in [d for d in sessions if f["ex_date"] <= d <= release]:
            mark = book.mark(f["event_id"], day)
            assert mark["phase"] == "declared_hkd" and abs(mark["net_hkd_per_share"]-float(f["declared_per_share_decimal"])) < 1e-12
            assert mark["released"] == (day > f["pay_date"])
            event_marks.append(mark)
            marks.append(mark)
        assert event_marks[0]["date"] == f["first_observed_processing_session"] and not event_marks[0]["released"] and event_marks[-1]["released"]
        facts.append(f)
        configs.append({"event_id": f["event_id"], "technical_config": event, "first_observed_processing_session": f["first_observed_processing_session"]})
    old_facts = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/bank_event_facts.json")
    old_configs = [{"event_id": r["event_id"], "technical_config": r["technical_config"]} for r in read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/native_schema_probe_v2.json")["rows"]]
    for directory in ["crypto_equity_dividend_completion_20261110_v19", "crypto_equity_dividend_narratives_20261110_v20", "crypto_equity_dividend_foreign_20261110_v21"]:
        old_facts += read(HERE.parent / directory / "eligible_source_event_facts.json")
        old_configs += read(HERE.parent / directory / "native_source_configs.json")
    all_facts, all_configs = old_facts + facts, old_configs + configs
    assert len(all_facts) == len({f["event_id"] for f in all_facts}) == 176
    assert len(all_configs) == len({f["event_id"] for f in all_configs}) == 176
    assert {f["event_id"] for f in all_facts} == {e["event_id"] for e in read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json")}
    combined = TimedDividends([r["technical_config"] for r in all_configs], read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/weekly_fx_observations.json"), max_age_days=14)
    assert len(combined.events) == 176
    save(HERE / "eligible_source_event_facts.json", facts)
    save(HERE / "native_source_configs.json", configs)
    save(HERE / "native_per_share_marks.json", marks)
    save(HERE / "all_event_facts.json", all_facts)
    save(HERE / "all_native_source_configs.json", all_configs)
    save(HERE / "remaining_event_inventory.json", [])
    save(HERE / "source_contract_validation.json", {"status": "PASS_CONDITIONAL_SOURCE_CONTRACTS_ONLY", "new_events": 2,
         "visually_verified_relevant_pages": 5, "new_native_per_share_marks": len(marks), "cumulative_conditional_event_contracts": 176,
         "remaining_source_contracts": 0, "combined_native_schema_events": len(combined.events), "cumulative_late_final_event_count": sum(f["final_amount_not_usable_at_ex_open"] for f in all_facts),
         "new_publication_timestamp_resolved": "TraHK 2025-04-24 19:17/19:18 HK", "contractual_ex_date_vs_processing_session_distinguished": True,
         "whole_universe_strategy_admission": "NOT_ADMITTED_PENDING_CAUSAL_FEATURE_REPAIR_AND_NATIVE_STRATEGY_RUNS",
         "actual_broker_credit_tax_and_custody_certification": "UNKNOWN", "independent_strategy_validation": False,
         "corrected_US_HK_returns_profit_campaign_win": "UNKNOWN", "no_orders_or_service_changes": True})
    print({"new_events": 2, "per_share_marks": len(marks), "cumulative": 176, "remaining_source_contracts": 0})


if __name__ == "__main__":
    main()
