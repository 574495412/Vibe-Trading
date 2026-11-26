"""Prepare old HKD notices for page QA; no admission or accounts here."""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import re

import pandas as pd

from common import HERE, read, save, sha


def normalized(path, pages):
    source = read(Path(path).parent / "pages.json")
    return " ".join(" ".join(source[p-1]["text"].split()) for p in pages)


def main():
    prior = HERE.parent / "crypto_equity_dividend_completion_20261110_v19"
    old = read(prior / "completion.json")
    frozen = {**old["frozen_hashes"], **old["evidence_hashes"], str(prior / "completion.json"): sha(prior / "completion.json")}
    for path, digest in frozen.items():
        assert sha(path) == digest, path
    fxmeta = read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")
    axis = pd.read_csv(fxmeta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    catalog = {e["event_id"]: e for e in read(prior / "remaining_event_inventory.json")}
    inventory = read(prior / "source_inventory.json")
    records = inventory["records"] if isinstance(inventory, dict) else inventory
    by_url = {r["url"]: r for r in records}
    guide = HERE / "sources/hkex_guide_2016_sections/original.pdf"
    guide_source = {"path": str(guide), "sha256": sha(guide), "pages": [3, 79, 87, 88, 91],
                    "url": read(guide.parent / "receipt.json")["requested_url"],
                    "roles": ["archived Section E/F updated July 2016; ordinary T+2 reconstruction and exceptions"]}
    facts = []
    hkex = [
        ("2018-04-27", "ltn20180228403", "2.85", "2018-06-01", [48, 49]),
        ("2018-08-21", "ltn20180808173", "3.64", "2018-09-20", [33]),
        ("2019-03-12", "ltn20190227176", "3.07", "2019-04-15", [52, 53]),
        ("2019-08-27", "ltn20190814125", "3.72", "2019-09-26", [35]),
        ("2020-03-11", "2020022600245", "2.99", "2020-04-15", [51, 52]),
        ("2020-09-01", "2020081900081", "3.71", "2020-09-15", [32]),
        ("2021-03-09", "2021022400237", "4.46", "2021-03-23", [56, 57]),
    ]
    for ex, stem, amount, pay, pages in hkex:
        path = prior / "sources" / ("hkex_0388_" + stem) / "original.pdf"
        receipt = read(path.parent / "receipt.json")
        meta = by_url[receipt["requested_url"]]
        unit_pages = [1]
        if not re.search(r"expressed in (?:Hong Kong dollar|HKD)", normalized(path, [1])):
            unit_pages = [p["page"] for p in read(path.parent / "pages.json") if "$/HK$/HKD Hong Kong dollar" in " ".join(p["text"].split())]
            assert len(unit_pages) == 1, str(path)
        fact = {"event_id": f"0388.HK:{ex}:dividend", "symbol": "0388.HK", "ex_date": ex,
                "declared_currency": "HKD", "declared_per_share_decimal": amount, "final_hkd_per_share_decimal": amount,
                "announcement_date": meta["release_time_hk"][:10], "payment_notice_date": meta["release_time_hk"][:10],
                "pay_date": pay, "pay_date_basis": "issuer expected cash dividend-warrant dispatch date; not broker credit",
                "ex_date_basis": "issuer explicit ex-dividend timetable",
                "sources": [{"url": meta["url"], "path": str(path), "sha256": sha(path), "pages": sorted({1, *pages, *unit_pages}),
                             "release_time_hk": meta["release_time_hk"], "roles": ["HKD unit, declaration, explicit ex-date, expected cash-warrant dispatch"]}]}
        facts.append(fact)
    candidates = read(prior / "early_HKD_contract_candidates.json")
    for row in candidates:
        event = row["event"]
        if event["symbol"] == "0388.HK" or event["event_id"] in {"1299.HK:2019-05-21:dividend", "0941.HK:2023-09-04:dividend"}:
            continue
        candidate = row["candidates"][0]
        assert len(candidate["unique_payment_dates"]) == 1
        path = Path(candidate["path"])
        amount = candidate["amounts"][0]["normalized_HKD"]
        register = candidate["registration_date_to_verify"]
        assert register in axis and axis[axis.index(register)-1] == event["date"]
        register_page = candidate["registration_pages"][-1]
        pay_page = candidate["payment_candidates"][0]["page"]
        amount_page = candidate["amounts"][0]["page"]
        # AIA's shareholder information page contains all three labelled fields.
        if event["symbol"] == "1299.HK":
            amount_page = register_page
        pages = sorted({register_page, pay_page, amount_page})
        direct = event["symbol"] == "1299.HK" and "Ex-dividend date" in normalized(path, [register_page])
        meta = candidate["metadata"]
        fact = {"event_id": event["event_id"], "symbol": event["symbol"], "ex_date": event["date"],
                "declared_currency": "HKD", "declared_per_share_decimal": amount, "final_hkd_per_share_decimal": amount,
                "announcement_date": meta["release_time_hk"][:10], "payment_notice_date": meta["release_time_hk"][:10],
                "pay_date": candidate["unique_payment_dates"][0], "pay_date_basis": "issuer stated payable date; not broker credit",
                "ex_date_basis": "issuer explicit ex-dividend timetable" if direct else "local reconstruction from issuer last-registration deadline and archived 2016 ordinary T+2 guide",
                "registration_date": register,
                "sources": [{"url": meta["url"], "path": str(path), "sha256": sha(path), "pages": pages,
                             "release_time_hk": meta["release_time_hk"], "roles": ["HKD declaration, payable date, last-registration deadline" if not direct else "HKD declaration, ex-date and payable date"]}]}
        if not direct:
            fact["sources"].append(guide_source)
            fact["ex_date_reconstruction_limit"] = "ordinary calendar rule, not a quoted issuer ex-date; no holiday-eve exception or weather revision inferred"
        facts.append(fact)
    # Ordinary and special components have one currency, one pay day, one
    # entitlement date and the same public source. Keep components explicit.
    key = "1299.HK:2019-05-21:dividend"
    path = prior / "sources/hkex_1299_ltn20190315005/original.pdf"
    meta = by_url[read(path.parent / "receipt.json")["requested_url"]]
    facts.append({"event_id": key, "symbol": "1299.HK", "ex_date": "2019-05-21", "declared_currency": "HKD",
                  "declared_per_share_decimal": "0.943", "final_hkd_per_share_decimal": "0.943",
                  "components": [{"nature": "final", "HKD_per_share_decimal": "0.848"}, {"nature": "special", "HKD_per_share_decimal": "0.095"}],
                  "announcement_date": meta["release_time_hk"][:10], "payment_notice_date": meta["release_time_hk"][:10],
                  "pay_date": "2019-06-06", "pay_date_basis": "issuer stated payable date; not broker credit",
                  "registration_date": "2019-05-22",
                  "ex_date_basis": "local reconstruction from issuer last-registration deadline and archived 2016 ordinary T+2 guide",
                  "sources": [{"url": meta["url"], "path": str(path), "sha256": sha(path), "pages": [219],
                               "release_time_hk": meta["release_time_hk"], "roles": ["ordinary and special components, one pay date, registration deadline"]}, guide_source]})
    assert len(facts) == len({f["event_id"] for f in facts}) == 33
    for fact in facts:
        assert Decimal(fact["declared_per_share_decimal"]) == Decimal(str(catalog[fact["event_id"]]["amount"]))
        assert fact["announcement_date"] < fact["ex_date"] <= fact["pay_date"]
        fact.update(final_amount_known_date=fact["announcement_date"], actual_conversion_date=None,
                    actual_broker_credit_and_tax_identity="UNKNOWN", default_cash_scenario="HKD counter, cash; optional scrip not elected",
                    visual_qa="PENDING", native_admission="NOT_ADMITTED_PENDING_PAGE_QA_AND_RECONSTRUCTION_REVIEW")
    save(HERE / "draft_event_facts.json", facts)
    required = {}
    for fact in facts:
        for source in fact["sources"]:
            for page in source["pages"]:
                key = (source["path"], page)
                entry = required.setdefault(key, {"path": source["path"], "page": page, "event_ids": [], "roles": [], "source_sha256": source["sha256"]})
                entry["event_ids"].append(fact["event_id"])
                entry["roles"] = sorted(set(entry["roles"] + source["roles"]))
    save(HERE / "required_pages.json", list(required.values()))
    save(HERE / "source_plan.json", {"scope": "Complete old HKD narrative source contracts; retain issuer-vs-reconstructed ex-date distinction",
         "old_goal_turn": "PROGRESS: v19 90 source contracts and 1819 native per-share checks",
         "protected_hashes": frozen, "ordinary_T2_reconstruction": "inference using issuer deadlines and archived July 2016 guide, not direct issuer ex-date",
         "no_returns_or_accounts_from_source_scripts": True, "native_owner_version": "0.1.18 local extension",
         "actual_broker_credit_tax_and_first_historical_timestamp": "UNKNOWN"})
    print({"draft_contracts": len(facts), "required_source_pages": len(required), "direct_ex": sum(f["ex_date_basis"].startswith("issuer explicit") for f in facts)})


if __name__ == "__main__":
    main()
