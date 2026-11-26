"""Bind reviewed security-specific legal facts to original SEC source objects."""
from fractions import Fraction
from pathlib import Path
import re

import pandas as pd

from common import HERE, read, save, sha

FACTS = {
    "ABMD":dict(category="cash_plus_nontradable_CVR",legal_date="2022-12-22",cash="380",cvr_max_cash="35",cvr_quantity="1",checks=["$380.00","up to $35.00","non-tradeable"],native_gap="Contingent amount and pre-open completion clock; never book the ceiling as fixed cash"),
    "ALXN":dict(category="mixed_cash_stock",legal_date="2021-07-21",cash="60",child="AZN",ratio="2.1243",checks=["2.1243 American depositary shares","$60 in cash"],native_gap="ADS versus ordinary-share election, whole delivery/CIL and pre-open clock"),
    "CERN":dict(category="cash_only",legal_date="2022-06-08",processing_date="2022-06-08",cash="95",checks=["$95.00","before the open of trading on June 8, 2022"],native_gap="SEC acceptance plus1h is later than the observed stop-session open"),
    "COG":dict(category="same_issuer_parent_rename",legal_date="2021-10-01",parent_new_symbol="CTRA",parent_ratio="1",alias_effective="2021-10-04",checks=["4.0146","CTRA","October 4, 2021"],native_gap="Alias quote continuity and cash distributions still require their own inputs",excluded_terms="4.0146 applies to Cimarex holders, not existing Cabot/COG shares"),
    "CTXS":dict(category="cash_only",legal_date="2022-09-30",processing_date="2022-09-30",cash="104",checks=["$104.00","September 30, 2022"],native_gap="Completion filed after the stop date; need earlier original publication clock"),
    "CXO":dict(category="stock_only",legal_date="2021-01-15",child="COP",ratio="1.46",checks=["1.46","ConocoPhillips"],native_gap="Exact CIL policy, next-session delivery and confirmation clocks"),
    "DISCA":dict(category="common_share_reclassification",legal_date="2022-04-08",child="WBD",ratio="1",old_class="Discovery Series A common",checks=["each share of Discovery Series A common stock","converted into one share of WBD common stock"],native_gap="Share class change and common successor aggregation; not a simple unchanged-class ticker alias",excluded_terms="0.241917 applies to Spinco shares; preferred conversion ratios do not apply to old common shares"),
    "DISCK":dict(category="common_share_reclassification",legal_date="2022-04-08",child="WBD",ratio="1",old_class="Discovery Series C common",checks=["each share of Discovery Series C common stock","converted into one share of WBD common stock"],native_gap="Share class change and common successor aggregation; not a simple unchanged-class ticker alias",excluded_terms="0.241917 applies to Spinco shares; preferred conversion ratios do not apply to old common shares"),
    "DRE":dict(category="stock_only",legal_date="2022-10-03",child="PLD",ratio="0.475",checks=["0.475","Prologis Common Stock"],native_gap="Agent versus formula CIL policy and whole delivery"),
    "FBHS":dict(category="parent_rename_with_distribution",legal_date="2022-12-14",parent_new_symbol="FBIN",parent_ratio="1",alias_effective="2022-12-15",child="MBC",ratio="1",checks=["one share of MasterBrand common stock for every one share","December 15, 2022"],native_gap="Retain MBC entitlement separately from parent quote identity; delivery and cash contract remain conditional"),
    "FLIR":dict(category="mixed_cash_stock",legal_date="2021-05-14",cash="28",child="TDY",ratio="0.0718",checks=["$28.00 in cash","0.0718"],native_gap="Known fixed cash plus whole stock/CIL and pre-open clock",excluded_terms="The $56 option-award provision is not common-share cash consideration"),
    "HFC":dict(category="holding_company_stock_exchange",legal_date="2022-03-14",processing_date="2022-03-15",child="DINO",ratio="1",checks=["converted into one validly issued","March 15, 2022"],native_gap="Different issuer; model native successor delivery and next-session liquidation, not a same-CIK alias"),
    "INFO":dict(category="stock_only",legal_date="2022-02-28",child="SPGI",ratio="0.2838",checks=["0.2838","S&P Global Common Stock"],native_gap="Exact CIL policy, whole delivery and pre-open completion clock"),
    "KSU":dict(category="mixed_cash_stock",legal_date="2021-12-14",cash="90",child="CP",ratio="2.884",checks=["2.884 common shares","$90.00 in cash"],native_gap="USD stock quote, known cash plus whole stock/CIL and pre-open clock",excluded_terms="$37.50 cash applies to preferred stock, not the common shares"),
    "LB":dict(category="parent_rename_with_distribution",legal_date="2021-08-02",parent_new_symbol="BBWI",parent_ratio="1",alias_effective="2021-08-03",child="VSCO",ratio="1/3",checks=["one share of Victoria’s Secret common stock for every three shares","Fractional shares"],native_gap="Parent survives; pooled fractional proceeds and custody are not modeled tradable fractional stock"),
    "MXIM":dict(category="stock_only",legal_date="2021-08-26",child="ADI",ratio="0.6300",checks=["0.6300","ADI Common Stock"],native_gap="Actual 0.6300 ratio, CIL policy and pre-open completion clock"),
    "NLSN":dict(category="cash_only",legal_date="2022-10-11",processing_date="2022-10-12",cash="28",checks=["$28.00 in cash","prior to the opening of trading on October 12, 2022"],native_gap="Principal known; actual payment remains unconfirmed and unavailable"),
    "PBCT":dict(category="stock_only_formula_CIL",legal_date="2022-04-01",processing_date="2022-04-04",child="MTB",ratio="0.118",checks=["0.118","cash in lieu of fractional shares"],native_gap="Five full pre-closing-day WSJ-reported NYSE closes, fractional rounding to0.001 and cash rounding to cents; not unknown agent-sale policy"),
    "TIF":dict(category="cash_only",legal_date="2021-01-07",processing_date="2021-01-07",cash="131.50",checks=["$131.50 in cash","prior to the opening of trading on January 7, 2021"],native_gap="Late SEC clock; earlier primary completion publication needed"),
    "TWTR":dict(category="cash_only",legal_date="2022-10-27",processing_date="2022-10-28",cash="54.20",checks=["$54.20 in cash","prior to the opening of the NYSE on October 28, 2022"],native_gap="Late SEC clock; earlier original completion publication needed"),
    "VAR":dict(category="cash_only",legal_date="2021-04-15",processing_date="2021-04-15",cash="177.50",checks=["$177.50 per share","prior to the opening of trading on April 15, 2021"],native_gap="One-hour SEC latency model is late despite filing shortly before opening"),
    "XLNX":dict(category="stock_only",legal_date="2022-02-14",child="AMD",ratio="1.7234",checks=["1.7234","AMD Common Stock"],native_gap="Exact CIL policy, whole delivery and pre-open completion clock"),
}


def main():
    protocol = read(HERE / "protocol.json")
    receipts = read(HERE / "runtime/filings_v1/receipts.json")
    rows = []
    for target in protocol["targets"]:
        symbol = target["symbol"]
        facts = dict(FACTS[symbol])
        source = next(r for r in receipts if r["role"] == "completion_filing_candidate" and symbol in r["symbols"])
        assert sha(source["path"]) == source["sha256"] and sha(source["text_path"]) == source["text_sha256"]
        text = Path(source["text_path"]).read_text()
        for fragment in facts.pop("checks"):
            assert fragment.casefold() in text.casefold(), (symbol,fragment)
        for key in ("ratio", "parent_ratio"):
            if key in facts:
                ratio = Fraction(facts[key])
                facts[key + "_exact"] = dict(numerator=ratio.numerator,denominator=ratio.denominator)
        known = pd.Timestamp(source["original_SEC_index_filing"]["acceptanceDateTime"]) + pd.Timedelta(hours=1)
        rows.append(dict(**target, **facts, source=source["url"], source_file=source["path"], source_sha256=source["sha256"],
            source_text=source["text_path"], source_text_sha256=source["text_sha256"],
            SEC_acceptance=source["original_SEC_index_filing"]["acceptanceDateTime"],
            SEC_available_at_plus1h=known.isoformat(), source_clock_is_not_broker_delivery=True,
            actual_payment_date=None, actual_payment_confirmed=False, full_strategy_admission=False))
    assert len(rows) == 22 and {r["symbol"] for r in rows} == set(FACTS)
    terms = read(HERE / "runtime/fraction_terms_v1/receipts.json")
    original = next(r for r in terms if "000119312521057178" in r["url"])
    text = Path(original["text_path"]).read_text()
    for fragment in ("The Wall Street Journal", "five (5)", "nearest one-thousandth", "nearest cent"):
        assert fragment in text
    pbct = next(r for r in rows if r["symbol"] == "PBCT")
    pbct["CIL_contract"] = dict(source=original["url"],source_file=original["path"],source_sha256=original["sha256"],
        reference="WSJ-reported NYSE closing-sale prices", sessions=5,
        window="five full trading days ending on the day before the legal closing date",
        fractional_rounding="nearest0.001 after aggregating the holder's shares", cash_rounding="nearest cent",
        actual_reference_prices_verified=False, payment_date=None, native_existing_agent_sale_contract_applicable=False)
    news = [r for r in receipts if r["role"] == "original_linked_news_exhibit" and "HFC" in r["symbols"]]
    typo = next(r for r in news if "MARCH 14, 2021" in Path(r["text_path"]).read_text())
    save(HERE / "event_book.json", dict(events=rows, original_member_count=505,
        primary_completion_filings=21, reviewed_member_events=22,
        HFC_original_exhibit_year_conflict=dict(source=typo["url"],source_file=typo["path"],source_sha256=typo["sha256"],
            original_dateline="MARCH 14, 2021",legal_completion_in_8K="2022-03-14",silently_repaired=False,
            not_used_as_preopen_publication_clock=True),
        child_identity_correction=read(HERE / "successor_identity_correction.json"),
        quote_end_dates_not_treated_as_completion=True, no_price_based_rights_or_timing_inference=True,
        no_broker_delivery_or_payment_certification=True, new_accounts_run=0, full_strategy_admission=False))
    print("EVENT_BOOK_BOUND",len(rows),"members",21,"primary completion filings",flush=True)


if __name__ == "__main__": main()
