"""Resolve publication and contractual-date versus processing-session evidence."""
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from common import HERE, read, save, sha


def main():
    for path, digest in read(HERE / "initial_state.json")["protected_hashes"].items():
        assert sha(path) == digest, path
    listing = read(HERE / "fund_listing_all_formats.json")
    assert listing["complete_all_formats"] and listing["all_format_row_count"] == listing["advertised_count"] == 3
    assert sha(listing["source_path"]) == listing["source_sha256"]
    rows = listing["all_format_rows"]
    def fund_source(stem, path, pages, role):
        row = next(r for r in rows if any(stem in d["url"] for d in r["documents"]))
        raw = row["release_time_raw"]
        assert raw.startswith("Release Time: 24/04/2025 ") and "02800" in row["stock_codes_raw"]
        known_time = "2025-04-24 " + raw[-5:]
        return {"url": next(d["url"] for d in row["documents"] if stem in d["url"]), "path": str(path), "sha256": sha(path),
                "pages": pages, "release_time_hk": known_time, "known_date": known_time[:10], "roles": [role]}
    v19 = HERE.parent / "crypto_equity_dividend_completion_20261110_v19"
    v20 = HERE.parent / "crypto_equity_dividend_narratives_20261110_v20"
    cm_path = v19 / "sources/hkex_0941_2023081000319/original.pdf"
    cm_meta = next(r for r in read(v19 / "source_inventory.json")["records"] if "2023081000319" in r["url"])
    fx_meta = read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")
    assert sha(fx_meta["source_HK_session_axis_path"]) == fx_meta["session_axis_sha256"]
    sessions = pd.read_csv(fx_meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    assert "2023-09-01" not in sessions and next(d for d in sessions if d >= "2023-09-01") == "2023-09-04"
    closure = HERE / "sources/hkex_closed_20230901/original.html"
    closure_text = " ".join(BeautifulSoup(closure.read_bytes(), "html.parser").get_text(" ", strip=True).split())
    assert "all trading sessions today" in closure_text and "have been cancelled" in closure_text and "01 Sep 2023" in closure_text
    save(HERE / "market_closure_evidence.json", {"url": read(closure.parent / "receipt.json")["requested_url"],
         "path": str(closure), "sha256": sha(closure), "publisher_news_date": "2023-09-01", "current_page_updated_date": "2023-12-18",
         "claim": "HKEX historical communication identifies all-session cancellation and no securities clearing/settlement services on 2023-09-01",
         "historical_first_publication_timestamp": "UNKNOWN", "actual_session_axis_path": fx_meta["source_HK_session_axis_path"],
         "actual_session_axis_sha256": fx_meta["session_axis_sha256"], "contractual_date": "2023-09-01", "first_observed_native_processing_session": "2023-09-04",
         "issuer_revision_to_September_4_is_not_claimed": True})
    facts = [{"event_id": "0941.HK:2023-09-04:dividend", "symbol": "0941.HK", "ex_date": "2023-09-01",
         "catalog_ex_date": "2023-09-04", "first_observed_processing_session": "2023-09-04", "declared_currency": "HKD",
         "declared_per_share_decimal": "2.43", "final_hkd_per_share_decimal": "2.43", "announcement_date": "2023-08-10",
         "payment_notice_date": "2023-08-10", "final_amount_known_date": "2023-08-10", "pay_date": "2023-09-25", "actual_conversion_date": None,
         "ex_date_basis": "issuer explicit 1 September contractual ex-date; native account processes pending events at first observed session on/after it",
         "date_reconciliation": "Catalog 4 September is first observed trading/processing session after full-day closure; issuer contractual ex-date stays 1 September. No issuer amendment to 4 September is inferred.",
         "pay_date_basis": "issuer stated payment date; not actual broker credit",
         "sources": [{"url": cm_meta["url"], "path": str(cm_path), "sha256": sha(cm_path), "pages": [1, 2],
                      "release_time_hk": cm_meta["release_time_hk"], "known_date": "2023-08-10", "roles": ["HKD amount, direct contractual ex-date, payable date, withholding conditions"]}]},
        {"event_id": "2800.HK:2025-04-29:dividend", "symbol": "2800.HK", "ex_date": "2025-04-29",
         "catalog_ex_date": "2025-04-29", "first_observed_processing_session": "2025-04-29", "declared_currency": "HKD",
         "declared_per_share_decimal": "0.22", "final_hkd_per_share_decimal": "0.22", "announcement_date": "2025-04-24",
         "payment_notice_date": "2025-04-24", "final_amount_known_date": "2025-04-24", "pay_date": "2025-05-30", "actual_conversion_date": None,
         "ex_date_basis": "issuer explicit ex-dividend date and independently located HKEX release times",
         "pay_date_basis": "issuer stated unit cash distribution payable date; not actual broker credit",
         "publication_clock_reconciliation": "Retain old current issuer-API effect_date 2025-06-30 as a conflicting catalogue field, not first publication; actual HKEX release is 24 April 19:17/19:18 HK. HKEX directory title is Announcement, not Dividend Announcement.",
         "sources": [fund_source("2025042402490", v20 / "sources/trahk_HKEX_2025042402490/original.pdf", [1], "signed unit dividend notice, direct ex-date and pay date; published 19:17"),
                     fund_source("2025042402498", HERE / "sources/trahk_HKEX_2025042402498/original.pdf", [1, 2], "updated collective-scheme distribution form, HKD unit amount and dates; published 19:18")]}]
    required = []
    for f in facts:
        assert f["announcement_date"] < f["ex_date"] <= f["pay_date"]
        f.update(visual_qa="PENDING", native_admission="NOT_ADMITTED_PENDING_VISUAL_AND_NATIVE_DATE_CHECKS",
                 actual_broker_credit_and_tax_identity="UNKNOWN", default_cash_scenario="HKD counter cash; gross input probe only")
        for s in f["sources"]:
            for page in s["pages"]:
                required.append({"path": s["path"], "page": page, "source_sha256": s["sha256"], "event_ids": [f["event_id"]], "roles": s["roles"]})
    save(HERE / "draft_event_facts.json", facts)
    save(HERE / "required_pages.json", required)
    print({"draft_events": 2, "required_pages": len(required), "native_first_session_case": "contractual Sep1 -> processing Sep4"})


if __name__ == "__main__":
    main()
