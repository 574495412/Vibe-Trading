"""Prepare remaining foreign-currency events for source and visual checks."""
from decimal import Decimal
from pathlib import Path
import re

import pandas as pd

from common import HERE, read, save, sha


def main():
    prior = HERE.parent / "crypto_equity_dividend_completion_20261110_v19"
    v20 = HERE.parent / "crypto_equity_dividend_narratives_20261110_v20"
    initial = read(HERE / "initial_state.json")
    for path, digest in initial["protected_hashes"].items():
        assert sha(path) == digest, path
    records = read(prior / "source_inventory.json")["records"] + read(HERE / "source_inventory.json")["records"]
    metadata = {Path(r["url"]).stem: r for r in records}

    def source(symbol, stem, pages, role):
        folder = "hkex_" + symbol.split(".")[0] + "_" + stem
        path = HERE / "sources" / folder / "original.pdf"
        if not path.exists():
            path = prior / "sources" / folder / "original.pdf"
        meta = metadata[stem]
        return {"url": meta["url"], "path": str(path), "sha256": sha(path), "pages": pages,
                "release_time_hk": meta["release_time_hk"], "known_date": meta["release_time_hk"][:10], "roles": [role]}

    def primary_cash_values(evidence, approximate_only=False):
        pages = read(Path(evidence["path"]).parent / "pages.json")
        text = " ".join(pages[p-1]["text"] for p in evidence["pages"])
        pattern = r"approximately\s+HK\$\s*([0-9]+\.[0-9]+)" if approximate_only else r"(?:HKD|HK\$)\s*([0-9]+\.[0-9]+)"
        return [Decimal(x) for x in re.findall(pattern, text)]

    catalog = {e["event_id"]: e for e in read(v20 / "remaining_event_inventory.json")}
    hsbc = [
        ("2018-02-22", "0.21", "2018-04-06", "ltn20180220215", [17], "ltn201803261097", "2018-03-26"),
        ("2018-05-17", "0.10", "2018-07-05", "ltn20180504303", [38], "ltn20180625798", "2018-06-25"),
        ("2018-08-16", "0.10", "2018-09-27", "ltn20180806253", [17], "ltn20180917824", "2018-09-17"),
        ("2018-10-11", "0.10", "2018-11-21", "ltn201810021315", [1], "ltn20181112858", "2018-11-12"),
        ("2019-02-21", "0.21", "2019-04-08", "ltn20190219111", [20], "ltn201903251132", "2019-03-25"),
        ("2019-05-16", "0.10", "2019-07-05", "ltn20190503301", [43], "ltn20190624909", "2019-06-24"),
        ("2019-08-15", "0.10", "2019-09-26", "ltn20190805007", [15], "ltn20190916387", "2019-09-16"),
        ("2019-10-10", "0.10", "2019-11-20", "ltn20191002807", [1], "2019111101162", "2019-11-11"),
        ("2021-03-11", "0.15", "2021-04-29", "2021022300284", [20], "2021041901479", "2021-04-19"),
    ]
    facts = []
    for ex, declared, pay, declaration, pages, final, conversion in hsbc:
        event_id = f"0005.HK:{ex}:dividend"
        sources = [source("0005.HK", declaration, pages, "declaration, direct ex-date, USD amount, issuer payable date"),
                   source("0005.HK", final, [1], "final HKD amount and actual forward conversion date")]
        facts.append({"event_id": event_id, "symbol": "0005.HK", "ex_date": ex, "declared_currency": "USD",
             "declared_per_share_decimal": declared, "final_hkd_per_share_decimal": str(primary_cash_values(sources[1], approximate_only=True)[0]),
             "announcement_date": sources[0]["known_date"], "payment_notice_date": sources[0]["known_date"],
             "pay_date": pay, "final_amount_known_date": sources[1]["known_date"], "actual_conversion_date": conversion,
             "ex_date_basis": "issuer explicit ex-dividend date", "sources": sources})
    sources = [source("0005.HK", "2024043000601", [1, 2], "ordinary and special USD declarations, aggregate, ex-date and issuer pay date"),
               source("0005.HK", "2024061100963", [2], "combined USD0.31, HKD2.420133 and actual 11 June forward conversion"),
               source("0005.HK", "2024061201063", [1, 2], "ordinary component corrected HKD amount and issuer pay date"),
               source("0005.HK", "2024061201067", [1, 2], "special component corrected HKD amount and issuer pay date"),
               source("0005.HK", "2024061100953", [1, 2], "retained earlier form reports combined amount under ordinary label; not added twice"),
               source("0005.HK", "2024061100961", [1, 2], "retained earlier form reports combined amount under special label; not added twice")]
    facts.append({"event_id": "0005.HK:2024-05-09:dividend", "symbol": "0005.HK", "ex_date": "2024-05-09",
         "declared_currency": "USD", "declared_per_share_decimal": "0.31", "final_hkd_per_share_decimal": "2.420133",
         "announcement_date": "2024-04-30", "payment_notice_date": "2024-04-30", "pay_date": "2024-06-21",
         "final_amount_known_date": "2024-06-11", "actual_conversion_date": "2024-06-11",
         "components": [{"nature": "ordinary", "declared_decimal": "0.10", "final_hkd_decimal": "0.780688", "component_amount_known_date": "2024-06-12"},
                        {"nature": "special", "declared_decimal": "0.21", "final_hkd_decimal": "1.639445", "component_amount_known_date": "2024-06-12"}],
         "component_reconciliation": "June 11 combined narrative already establishes aggregate; June 12 component forms reconcile to it. Two June 11 forms each repeating the aggregate are not two entitlements.",
         "ex_date_basis": "issuer explicit ex-dividend date", "sources": sources})

    guide = v20 / "sources/hkex_guide_2016_sections/original.pdf"
    guide_source = {"url": read(guide.parent / "receipt.json")["requested_url"], "path": str(guide), "sha256": sha(guide),
                    "pages": [3, 79, 87, 88, 91], "roles": ["conditional ordinary T+2 reconstruction; E/F labelled July 2016; exceptions retained"]}
    pingan = [
        ("2018-06-07", "1.20", "2018-07-13", "2018-06-08", "ltn20180523978", [9, 10]),
        ("2018-09-06", "0.62", "2018-10-11", "2018-09-07", "ltn20180821259", [85, 86]),
        ("2019-05-23", "1.10", "2019-06-28", "2019-05-24", "ltn201904293488", [6, 7]),
        ("2019-09-04", "0.75", "2019-10-11", "2019-09-05", "ltn20190815756", [1, 2]),
        ("2020-05-08", "1.30", "2020-06-08", "2020-05-11", "2020040901118", [5, 6]),
        ("2020-09-16", "0.80", "2020-10-23", "2020-09-17", "2020082701126", [1, 2]),
        ("2021-04-22", "1.40", "2021-05-24", "2021-04-23", "2021032502026", [13, 14]),
        ("2021-09-28", "0.88", "2021-10-25", "2021-09-29", "2021082600672", [1, 2]),
    ]
    for ex, amount, pay, register, stem, pages in pingan:
        event_id = f"2318.HK:{ex}:dividend"
        evidence = source("2318.HK", stem, pages, "reaffirmed CNY dividend, final HKD amount, last-registration deadline and indicative H-share payable date")
        primary_values = primary_cash_values(evidence)
        final_cash = sum(primary_values[:2]) if ex == "2018-06-07" else primary_values[0]
        fact = {"event_id": event_id, "symbol": "2318.HK", "ex_date": ex, "declared_currency": "CNY",
             "declared_per_share_decimal": amount, "final_hkd_per_share_decimal": str(final_cash),
             "announcement_date": evidence["known_date"], "payment_notice_date": evidence["known_date"],
             "pay_date": pay, "final_amount_known_date": evidence["known_date"], "actual_conversion_date": None,
             "declaration_knowledge_basis": "conservative reaffirming notice date, not claimed first declaration",
             "conversion_date_status": "published average fixing interval/method is not a disclosed actual conversion transaction date",
             "registration_date": register, "ex_date_basis": "local ordinary T+2 reconstruction from issuer deadline and frozen actual HK sessions",
             "sources": [evidence, guide_source]}
        if ex == "2018-06-07":
            fact["components"] = [{"nature": "final", "declared_decimal": "1.00", "final_hkd_decimal": "1.230957"},
                                  {"nature": "special", "declared_decimal": "0.20", "final_hkd_decimal": "0.246191"}]
        facts.append(fact)
    assert len(facts) == len({f["event_id"] for f in facts}) == 18
    axis_meta = read(HERE.parent / "crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")
    sessions = pd.read_csv(axis_meta["source_HK_session_axis_path"], usecols=["date"])["date"].tolist()
    required = {}
    for fact in facts:
        assert Decimal(fact["final_hkd_per_share_decimal"]) == Decimal(str(catalog[fact["event_id"]]["amount"]))
        assert fact["announcement_date"] < fact["ex_date"] <= fact["pay_date"]
        if "components" in fact:
            assert sum(Decimal(c["declared_decimal"]) for c in fact["components"]) == Decimal(fact["declared_per_share_decimal"])
            assert sum(Decimal(c["final_hkd_decimal"]) for c in fact["components"]) == Decimal(fact["final_hkd_per_share_decimal"])
        if "registration_date" in fact:
            register = fact["registration_date"]
            assert sessions[sessions.index(register)-1] == fact["ex_date"]
        fact.update(visual_qa="PENDING", native_admission="NOT_ADMITTED_PENDING_VISUAL_AND_SOURCE_CHECKS",
                    actual_broker_credit_and_tax_identity="UNKNOWN", default_cash_scenario="HKD cash for Hong Kong H/ordinary shares; no scrip/ADR alternative")
        for source_row in fact["sources"]:
            for page in source_row["pages"]:
                key = (source_row["path"], page)
                row = required.setdefault(key, {"path": source_row["path"], "page": page, "source_sha256": source_row["sha256"], "event_ids": [], "roles": []})
                row["event_ids"].append(fact["event_id"])
                row["roles"] = sorted(set(row["roles"] + source_row["roles"]))
    save(HERE / "draft_event_facts.json", facts)
    save(HERE / "required_pages.json", list(required.values()))
    print({"draft_events": len(facts), "required_pages": len(required), "direct_ex_dates": 10, "ordinary_T2_reconstructions": 8})


if __name__ == "__main__":
    main()
