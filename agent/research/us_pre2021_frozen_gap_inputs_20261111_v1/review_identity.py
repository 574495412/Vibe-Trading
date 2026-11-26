"""Bind observed price candidates to original classes and explicit exclusions."""
from pathlib import Path
import importlib.util
import pandas as pd
import exchange_calendars as xcals

from common import HERE, STUDIES, read, save, sha


def main():
    parser=STUDIES/"broad_universe_source_audit_20261105_v1/link_covers.py"
    spec=importlib.util.spec_from_file_location("frozen_cover_linker",parser)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    captures=read(HERE/"runtime/sources_v1/cover_receipts.json")
    missing=read(HERE/"runtime/missing_covers_v1/receipts.json")
    extra={r["symbol"]:r for r in missing if r["status"]=="captured" and r["name"].endswith("original_cover")}
    reviewed={r["symbol"] for r in captures}
    captures += [extra[s] for s in ("XRX","VNT") if s not in reviewed]
    identities=[]
    previous={"HWM":"ARNC","LUMN":"CTL","RTX":"UTX","TT":"IR"}
    for r in captures:
        symbol=r["symbol"]
        if symbol in extra:r=extra[symbol]
        item=dict(symbol=symbol, expected_2020_cik=r["cik"], original_report_captured=r["status"]=="captured")
        if r["status"]=="captured":
            assert sha(r["path"])==r["sha256"]
            securities=module.linked_securities(Path(r["path"]).read_bytes())
            expected=previous.get(symbol,symbol)
            matches=[s for s in securities if s["symbol"]==expected and s["entity"].get("ciks")==[r["cik"]] and s["titles"]]
            item.update(file=r["path"],sha256=r["sha256"],SEC_filing=r.get("SEC_filing"),
                expected_historic_symbol=expected,matching_contexts=matches,
                exact_context_cik_class_linked=bool(matches),all_observed_security_rows=securities)
        identities.append(item)
    myl=extra["MYL"]
    securities=module.linked_securities(Path(myl["path"]).read_bytes())
    myl_matches=[s for s in securities if s["symbol"]=="MYL" and s["entity"].get("ciks")==["0001623613"] and s["titles"]]
    assert myl_matches
    notices={}
    for folder in ("sources_v1","supplement_v1","missing_covers_v1"):
        for r in read(HERE/f"runtime/{folder}/receipts.json"):
            if r["status"]=="captured":notices[r["name"]]=r
    required={
        "AEP_transfer":("October 1, 2020","Common Stock"),
        "BKR_transfer_prior":("December 7, 2021","Class A"),
        "EVRG_transfer":("December 28, 2022","30034W106"),
        "HON_transfer":("May 11, 2021","HON"),
        "LUMN_rename":("Sept. 18, 2020","CTL to LUMN"),
        "APA_completed_reorganization":("one-for-one","March 2, 2021","03743Q108"),
        "VTRS_market_segments":("November 17, 2020","N59465109","92556V106"),
        "MYL_completed_conversion":("exchanged for one share","Viatris"),
        "CARR_market_segments":("April 3, 2020","regular way"),
        "OTIS_regular_way":("April 3, 2020","regular-way"),
        "HWM_separation":("April 1, 2020","every four shares"),
        "TT_completed_separation":("February 29, 2020","0.8824"),
        "RTX_completed_merger":("April 3, 2020","2.3348"),
        "VNT_completed_distribution_correct_cik":("12:01 a.m. on October 9, 2020","independent public company"),
        "XRX_exchange_mapping":("September 21, 2021","98421M106"),
    }
    for name, terms in required.items():
        r=notices[name];assert sha(r["path"])==r["sha256"]
        text=Path(r["text_path"]).read_text()
        assert all(t.lower() in text.lower() for t in terms),name
    calendar=xcals.get_calendar("XNYS")
    ipos=[]
    for symbol,regular in (("CARR","2020-04-03"),("OTIS","2020-04-03"),("VNT","2020-10-09")):
        sessions=calendar.sessions_in_range(regular,"2022-12-31")
        ipos.append(dict(symbol=symbol,regular_way_first_session=regular,
            first_253_regular_sessions_observed=str(sessions[252].date()),
            initial_2020_12_31_price_window_available=False,pre_regular_observations_not_admitted=True,
            not_an_instruction_to_fill_prelisting_prices=True,factor_or_trading_admission=False))
    save(HERE/"identity_review.json",dict(original_selection_members=505,original_cover_reviews=identities,
        cover_linker_path=str(parser),cover_linker_sha256=sha(parser),
        notices={name:dict(path=notices[name]["path"],sha256=notices[name]["sha256"],url=notices[name]["url"],
            text_path=notices[name]["text_path"],SEC_filing=notices[name].get("SEC_filing")) for name in required},
        original_MYL_cover=dict(path=myl["path"],sha256=myl["sha256"],matching_contexts=myl_matches),
        actual_regular_way_warmup=ipos,
        five_complex_histories_retain_action_or_unit_gap=[
            dict(symbol="APA",reason="CIK0000006769 Apache becomes CIK0001841666 APA holding company; exact1:1 conversion and newCUSIP, not same-share alias",processing_session="2021-03-02"),
            dict(symbol="HWM",reason="Before2020-04-01 HWM package history refers to oldARNC; oldshares retained plus1/4 newARNC and fractional cash; published zero split field is not total-return completeness"),
            dict(symbol="RTX",reason="Before2020-04-03 package history representsUTX; retains parent plus1CARR and0.5OTIS rights. 2.3348 belongs to RTN holders and1.589 is a vendor price factor"),
            dict(symbol="TT",reason="OldIR renamedTT after distribution plus0.8824 newIR entitlement;1.289 vendor price factor is not quantity"),
            dict(symbol="VTRS",reason="2020 earlier package quotes include MYL predecessor CIK0001623613 ordinary shares, not Upjohn/Viatris CIK0001792044 already-listed common. Before Nov17 needs exact successor history, not same-CIK alias")],
        AEP_source_start_one_session_after_documented_transfer=dict(documented_transfer="2020-10-01",Sina_first="2020-10-02",issuer_notice_date_not_rewritten=True),
        seven_conditional_price_repairs=["AEP","BKR","CBOE","EVRG","HON","LUMN","XRX"],
        new_members_added=0,no_forward_publication_certification=True,full_strategy_admission=False))
    assert len(identities)==15
    print("IDENTITY_REVIEW 15 original members; 7 conditional price repairs, 3 genuine short regular histories, 5 complex histories retained")


if __name__=="__main__":main()
