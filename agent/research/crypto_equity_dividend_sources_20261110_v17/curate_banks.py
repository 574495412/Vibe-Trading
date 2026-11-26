"""Reconcile all 33 existing bank events to primary notice fields and revisions.

Produces evidence, not an admitted native config. Unknown actual fixing clocks,
FX availability, precision and custody/receipt remain explicit.
"""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evidence(form):
    return {k: form[k] for k in ["url", "local_path", "sha256", "document_date", "known_date", "release_time_hk"]}


def main():
    old = read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/event_catalog.json")
    events = [e for e in old if e["symbol"] in {"3988.HK", "0939.HK", "1398.HK"}]
    assert len(events) == 33
    forms = read(HERE / "primary_form_facts.json")
    assert not read(HERE / "form_parse_receipt.json")["errors"]
    narratives = {(r["symbol"], r["ex_date"]): r for r in read(HERE / "narrative_facts.json")}
    page_receipts = read(HERE / "page_render_receipts.json") if (HERE / "page_render_receipts.json").exists() else []
    observed = {(r["path"], r["page"]): r for r in page_receipts
                if r["render_exit_code"] == 0 and r.get("visually_observed") and r.get("relevant_fields_match_extraction")}
    final, qa = [], {}
    for event in events:
        symbol, ex = event["symbol"], event["date"]
        row = {"event_id": event["event_id"], "symbol": symbol, "ex_date": ex,
               "old_hkd_per_share": event["amount"], "old_payment_date": event["pay_date"],
               "payment_receipt_status": "issuer scheduled/dispatch date only; broker receipt UNKNOWN",
               "currency_election_scenario": "default HKD; no RMB election is assumed",
               "tax_identity_and_actual_tax_rate": "UNKNOWN; native model requires explicit scenarios",
               "native_input_admission": "NOT_ADMITTED"}
        narr = narratives.get((symbol, ex))
        if narr:
            path = HERE / "sources" / narr["source_name"] / "original.pdf"
            receipt = read(path.parent / "receipt.json")
            pages = read(path.parent / "pages.json")
            text = " ".join(pages[i-1]["text"] for i in narr["pages"])
            denominator = narr.get("source_final_share_denominator", 1)
            source_amount = str((Decimal(narr["final_hkd_per_share"]) * denominator).normalize())
            assert source_amount in text, (row["event_id"], source_amount)
            for day in [ex, narr["pay_date"]]:
                token = pd.Timestamp(day).strftime("%-d %B %Y").replace(" ", "")
                assert token in re.sub(r"[^A-Za-z0-9]", "", text), (row["event_id"], token)
            row.update(declared_currency="CNY", declared_per_share_decimal=narr["declared_per_share"],
                final_hkd_per_share_decimal=narr["final_hkd_per_share"], pay_date=narr["pay_date"],
                declaration_evidence_date=narr["announcement_date"], payment_evidence_date=narr["announcement_date"],
                final_amount_known_date=narr["announcement_date"], actual_conversion_date=narr["conversion_date"],
                actual_conversion_date_status="explicit AGM fixing formula", amount_approximate=narr["published_amount_approximate"],
                source_notice_type="issuer AGM narrative", source_note=narr.get("note"),
                source_final_amount=source_amount, source_final_share_denominator=denominator,
                sources=[{"url": receipt["requested_url"], "local_path": str(path), "sha256": sha(path), "pages": narr["pages"]}])
            for page in narr["pages"]:
                qa[(str(path), page)] = {"path": str(path), "page": page, "event_ids": [row["event_id"]]}
        else:
            dated = [f for f in forms if f["symbol"] == symbol and f["ex_date"] == ex]
            periods = {f["period_key"] for f in dated}
            assert len(periods) == 1, row["event_id"]
            chain = [f for f in forms if f["period_key"] in periods]
            fixed = [f for f in chain if f["default_payment"]]
            assert fixed, row["event_id"]
            latest = max(fixed, key=lambda f: f["known_date"])
            amount = latest["default_payment"]["per_share_decimal"]
            first_fixed = min((f for f in fixed if f["default_payment"]["per_share_decimal"] == amount), key=lambda f: f["known_date"])
            prior = [f for f in chain if f["known_date"] < ex and f["ex_date"] == ex
                     and f["declared"]["per_share_decimal"] == latest["declared"]["per_share_decimal"]]
            assert prior, row["event_id"]
            declaration = max(prior, key=lambda f: f["known_date"])
            assert declaration["payment_date"] == latest["payment_date"]
            row.update(declared_currency="CNY", declared_per_share_decimal=latest["declared"]["per_share_decimal"],
                final_hkd_per_share_decimal=amount, pay_date=latest["payment_date"],
                declaration_evidence_date=declaration["known_date"], payment_evidence_date=declaration["known_date"],
                final_amount_known_date=first_fixed["known_date"], actual_conversion_date=None,
                actual_conversion_date_status="UNKNOWN: announcement form establishes final amount by publication, not exact fixing day",
                amount_approximate=False, source_notice_type="issuer announcement form / revision chain",
                sources=[evidence(f) for f in {f["sha256"]: f for f in [declaration, first_fixed]}.values()],
                all_period_form_revisions=[{"known_date": f["known_date"], "url": f["url"],
                    "declared": f["declared"], "default_payment": f["default_payment"], "ex_date": f["ex_date"],
                    "payment_date": f["payment_date"]} for f in sorted(chain, key=lambda f: f["known_date"])])
            for f in [declaration, first_fixed]:
                qa[(f["local_path"], 1)] = {"path": f["local_path"], "page": 1, "event_ids": [row["event_id"]]}
        assert row["declaration_evidence_date"] < ex <= row["pay_date"]
        delta = Decimal(row["final_hkd_per_share_decimal"]) - Decimal(str(event["amount"]))
        assert abs(delta) < Decimal("0.000001"), (row["event_id"], str(delta))
        row.update(old_vs_primary_hkd_difference=float(delta),
            old_amount_matches_within_1e_6=True,
            final_amount_not_usable_at_ex_open=row["final_amount_known_date"] >= ex,
            calendar_days_final_published_after_ex=(pd.Timestamp(row["final_amount_known_date"]) - pd.Timestamp(ex)).days,
            page_visual_qa="PENDING")
        checks = [(s["local_path"], page) for s in row["sources"] for page in s.get("pages", [1])]
        if all(key in observed and observed[key]["source_sha256"] == sha(key[0]) for key in checks):
            row["page_visual_qa"] = "PASS_SELECTED_RELEVANT_FIELDS"
        final.append(row)
    save("bank_event_facts.json", final)
    save("required_page_qa.json", sorted(qa.values(), key=lambda r: (r["path"], r["page"])))
    # Prove the old recorded feature inputs actually booked each final vendor
    # dividend on the ex-date; never create a substitute factor/account.
    accounts = read(HERE.parent / "crypto_equity_rank_buffer_20261110_v14/results.json")["accounts"]
    base = next(r for r in accounts if r["key"] == "HK_full_off_standard_gross")
    bridge = yaml.safe_load((Path(base["run_dir"]) / "data_bridge.yaml").read_text())
    frames = {s["symbol"]: (s["path"], pd.read_csv(s["path"], index_col=0, parse_dates=True))
              for s in bridge["sources"] if s["symbol"] in {"3988.HK", "0939.HK", "1398.HK"}}
    features = []
    for e in final:
        path, f = frames[e["symbol"]]
        i = f.index.get_loc(pd.Timestamp(e["ex_date"]))
        assert i > 0
        implied = f.iloc[i].total_return / f.iloc[i-1].total_return * f.iloc[i-1].close - f.iloc[i].close
        assert abs(implied - e["old_hkd_per_share"]) < 1e-8
        features.append({"event_id": e["event_id"], "source_path": path, "source_sha256": sha(path),
                         "implied_exdate_cash": float(implied), "old_hkd_per_share": e["old_hkd_per_share"],
                         "error": float(implied - e["old_hkd_per_share"]),
                         "later_final_amount": e["final_amount_not_usable_at_ex_open"]})
    save("native_bank_feature_reconciliation.json", features)
    late_ids = {e["event_id"] for e in final if e["final_amount_not_usable_at_ex_open"]}
    held = read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/held_event_exposure.json")
    exposure = []
    for a in read(HERE.parent / "crypto_equity_dividend_cash_20261110_v15/native_account_exposure.json"):
        fact_by_id = {e["event_id"]: e for e in final}
        impacted = [dict(e, late_final_fx=True, known_date=fact_by_id[e["event_id"]]["final_amount_known_date"],
                         clock_evidence="v17 primary bank notice; replaces v15 HSBC-only flag")
                    for e in held if e["key"] == a["key"] and e["event_id"] in late_ids and e["quantity"] > 0]
        exposure.append({"key": a["key"], "held_late_bank_events": len(impacted),
                         "affected_old_claim_face_hkd": sum(e["accrued_hkd"] for e in impacted),
                         "events": impacted, "not_an_overstatement_or_counterfactual_profit": True})
    save("native_bank_held_exposure.json", exposure)
    save("curation_receipt.json", {"created_at_utc": datetime.now(timezone.utc).isoformat(), "existing_bank_events": len(final),
         "forms_mapped_events": sum(e["source_notice_type"].startswith("issuer announcement") for e in final),
         "narrative_mapped_events": len(narratives), "late_final_amount_events": len(late_ids),
         "late_event_ids": sorted(late_ids), "actual_native_feature_rows_reconciled": len(features),
         "required_source_pages": len(qa), "observed_source_pages_including_payment_exception": len(observed),
         "source_visual_qa": "PASS_SELECTED_RELEVANT_FIELDS" if all(r["page_visual_qa"].startswith("PASS") for r in final) else "PENDING",
         "native_data_admission": "NOT_ADMITTED",
         "exact_conversion_day_missing": sum(e["actual_conversion_date"] is None for e in final),
         "native_schema_gap": "v17 supports an explicitly undisclosed fixing day and independent notices; schema acceptance is not real-data admission",
         "market_FX_first_publication": "UNRESOLVED; monthly metadata does not establish per-row history",
         "new_historical_strategy_runs": 0, "new_investment_candidates": 0, "corrected_profit_win": "UNKNOWN"})
    print(read(HERE / "curation_receipt.json"))


if __name__ == "__main__":
    main()
