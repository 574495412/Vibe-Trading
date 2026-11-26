"""Bind the five economic events to exact legal identities and real quote files."""
from pathlib import Path
import pandas as pd
import yaml
import exchange_calendars as xcals

from backtest.loaders.equity_return_inputs import reviewed_event_return_components
from common import HERE,STUDIES,read,save,sha


def main():
    for path,digest in read(HERE/"protocol.json")["inputs_sha256"].items():assert sha(path)==digest
    read(HERE/"cash_scenarios_plan.json")
    out=HERE/"runtime/event_inputs_v2";out.mkdir(exist_ok=False)
    prior=STUDIES/"us_pre2021_frozen_gap_inputs_20261111_v1"
    identities=read(prior/"identity_review.json")
    notices=identities["notices"]
    myl_index=next(r for r in read(prior/"runtime/supplement_v1/receipts.json") if r["name"]=="MYL_index")
    assert sha(myl_index["path"])==myl_index["sha256"]
    columns=read(myl_index["path"])["filings"]["recent"]
    at=columns["accessionNumber"].index("0001193125-20-298224")
    notices["MYL_completed_conversion"]["SEC_filing"]={k:v[at] for k,v in columns.items() if isinstance(v,list) and len(v)>at}
    cohort=read(prior/"native_input_review.json")
    sources={r["symbol"].removesuffix(".US"):r["path"] for r in yaml.safe_load(Path(cohort["bridge_path"]).read_text())["sources"]}
    normalized={r["symbol"]:r for r in read(prior/"frozen_source_comparison.json")["rows"] if r.get("path")}
    captured={r["symbol"]:r for r in read(HERE/"runtime/quotes_v1/receipts.json") if r["status"]=="captured"}
    alts=read(STUDIES/"us_pre2021_security_continuity_20261111_v1/runtime/window_gap_review_v1/comparisons.json")
    apa=next(r for r in alts if r["symbol"]=="APA")
    assert sha(apa["path"])==apa["sha256"]
    nominal_file=STUDIES/"broad_price_units_20261105_v1/release_subset.parquet"
    raw=pd.read_parquet(nominal_file)
    # Keep a visible input artifact that can express only an explicit published zero.
    zero_rows=[]
    for s,day in (("APA","2021-03-02"),("HWM","2020-04-01"),("RTX","2020-04-03"),("TT","2020-03-02"),("VTRS","2020-11-17")):
        label=normalized[s]["package_label"]
        r=raw.loc[raw.ticker.eq(label)&raw.date.eq(pd.Timestamp(day))]
        assert len(r)==1 and float(r.iloc[0].dividends)==0.
        zero_rows.append(dict(symbol=s,date=day,package_label=label,published_dividend=float(r.iloc[0].dividends),
            source_path=str(nominal_file),source_sha256=sha(nominal_file),zero_is_published_not_an_unknown_default=True,
            legal_absence_and_historical_publication_not_certified=True))
    save(out/"published_zero_candidates.json",dict(rows=zero_rows))
    cash_source=out/"published_zero_candidates.json"
    def identity(key,cik,cls,kind="common_stock"):
        return dict(security_id=key,issuer_cik=cik,share_class=cls,security_type=kind,quote_currency="USD")
    idents={
        "APA_old":identity("Apache_old_common","0000006769","Common Stock, $0.625 par value"),
        "APA_new":identity("APA_holding_common","0001841666","Common Stock, $0.625 par value"),
        "HWM":identity("Arconic_Howmet_retained_common","0000004281","Common Stock, par value $1.00 per share"),
        "ARNC":identity("Arconic_new_common","0001790982","Common Stock, par value $0.01 per share"),
        "RTX":identity("UTC_RTX_retained_common","0000101829","Common Stock, par value $1.00 per share"),
        "CARR":identity("Carrier_common","0001783180","Common Stock, par value $0.01 per share"),
        "OTIS":identity("Otis_common","0001781335","Common Stock, par value $0.01 per share"),
        "TT":identity("OldIR_Trane_retained_ordinary","0001466258","Ordinary Shares, Par Value $1.00 per Share","ordinary_shares"),
        "IR":identity("NewIR_common","0001699150","Common Stock, par value $0.01 per share"),
        "MYL":identity("Mylan_ordinary","0001623613","Ordinary shares, nominal value EUR0.01","ordinary_shares"),
        "VTRS":identity("Viatris_common","0001792044","Common Stock, par value $0.01 per share")}
    def quote(key,path,day,review):
        stamp=pd.Timestamp(day).tz_localize("America/New_York")+pd.Timedelta(hours=17)
        return {**idents[key],"source_path":path,"source_sha256":sha(path),"date":day,"known_at":stamp.isoformat(),
            "price_basis":"reviewed_nominal_candidate","unit_review_source":review}
    cal=xcals.get_calendar("XNYS")
    sessions=cal.sessions_in_range("2019-01-01","2023-01-10")
    sources_corpus=read(HERE/"runtime/sources_v1/receipts.json")
    ir=next(r for r in sources_corpus if r["name"]=="IR_2020Q3_completed_ratio" and r["status"]=="captured")
    index_path=STUDIES/"broad_universe_source_audit_20261105_v1/sec_raw/0001699150/submissions.json"
    index=read(index_path)["filings"]["recent"];i=index["accessionNumber"].index("0001628280-20-015382")
    ir["SEC_filing"]={k:v[i] for k,v in index.items() if isinstance(v,list) and len(v)>i}
    filings=read(STUDIES/"broad_price_units_20261105_v1/filings_parsed.json")["filings"]
    utc=next(r for r in filings if r["filing"]["accessionNumber"]=="0001140361-20-005675")
    utc_ref=dict(path=utc["file"],sha256=utc["source_sha256"],url=utc["url"],SEC_filing=utc["filing"])
    plans=[
        ("APA","successor","2021-03-02","APA_old",apa["path"],[("APA_new",sources["APA"],1,1)],notices["APA_completed_reorganization"],"2021-03-01",notices["APA_completed_reorganization"]),
        ("HWM","distribution","2020-04-01","HWM",captured["ARNC"]["path"],[("HWM",sources["HWM"],1,1),("ARNC",captured["ARNC"]["path"],1,4)],notices["HWM_separation"],None,notices["HWM_separation"]),
        ("RTX","distribution","2020-04-03","RTX",normalized["RTX"]["path"],[("RTX",sources["RTX"],1,1),("CARR",sources["CARR"],1,1),("OTIS",sources["OTIS"],1,2)],utc_ref,None,notices["RTX_completed_merger"]),
        ("TT","distribution","2020-03-02","TT",normalized["TT"]["path"],[("TT",sources["TT"],1,1),("IR",sources["IR"],8824,10000)],ir,None,ir),
        ("VTRS","successor","2020-11-17","MYL",captured["MYL"]["path"],[("VTRS",sources["VTRS"],1,1)],notices["MYL_completed_conversion"],None,notices["MYL_completed_conversion"])]
    cases={};results=[]
    for symbol,kind,day,old,old_path,legs,terms,publisher_day,completion in plans:
        assert sha(terms["path"])==terms["sha256"] and sha(completion["path"])==completion["sha256"]
        if publisher_day:
            known=pd.Timestamp(publisher_day+" 23:59:59",tz="America/New_York")+pd.Timedelta(hours=1)
            model="Original publisher date at NY day-end plus one hour, not historical dissemination certification"
        else:
            f=completion.get("SEC_filing")
            assert f and f.get("acceptanceDateTime"),(symbol,"missing exact SEC acceptance")
            known=pd.Timestamp(f["acceptanceDateTime"])+pd.Timedelta(hours=1)
            model="Exact SEC filing acceptance plus one hour; current capture is not historical feed vintage"
        previous=str(cal.previous_session(day).date())
        event=dict(event_id=symbol+"-"+day+"-stock-entitlement",kind=kind,date=day,previous_session=previous,
            previous_security_id=idents[old]["security_id"],source_path=terms["path"],source_sha256=terms["sha256"],
            legal_ratio_source=terms["url"],legal_terms_reviewed=True,terms_known_at=known.isoformat(),
            availability_model=model,completion_source_path=completion["path"],completion_source_sha256=completion["sha256"],
            legs=[{**idents[key],"quantity_numerator":n,"quantity_denominator":d} for key,path,n,d in legs])
        old_quote=quote(old,old_path,previous,"Date-bounded original identity or explicit frozen publisher normalization; candidates, not certified trades")
        ends={idents[key]["security_id"]:quote(key,path,day,"Nominal source observation bound to this dated issuer/class; conditional source units") for key,path,n,d in legs}
        cash=dict(status="reviewed",source_path=terms["path"],source_sha256=terms["sha256"],amount_per_previous_share=0.,
            currency="USD",known_at=known.isoformat(),model="Pure-stock feature terms; fractional stock rights valued at quote, not broker cash-in-lieu")
        zero=dict(status="reviewed",source_path=str(cash_source),source_sha256=sha(cash_source),amount_per_previous_share=0.,
            currency="USD",known_at=(pd.Timestamp(day).tz_localize("America/New_York")+pd.Timedelta(hours=17)).isoformat(),
            model="Explicit publisher-zero candidate only; independent absence certification pending")
        common=dict(previous_quote=old_quote,end_quotes=ends,cash_consideration=cash,sessions=sessions,as_of="2021-03-31T21:00:00Z")
        strict=reviewed_event_return_components(event,ordinary_cash={"status":"unknown"},**common)
        conditional=reviewed_event_return_components(event,ordinary_cash=zero,**common)
        assert strict["gross_security_return"] is None and conditional["complete_return"]
        cases[symbol]=dict(event=event,previous_quote=old_quote,end_quotes=ends,cash_consideration=cash,
            publisher_zero_candidate=zero,strict_result=strict,conditional_result=conditional)
        results.append(dict(symbol=symbol,strict_gross_return=None,conditional_publisher_zero_gross_return=conditional["gross_security_return"],
            previous_close=conditional["previous_nominal_close"],stock_entitlement_value=conditional["stock_value_per_previous_share"],
            primary_cash_absence_certified=False,account_run=False))
    save(out/"cases.json",cases)
    save(HERE/"event_component_review.json",dict(case_count=5,native_component_calls=10,strict_complete_returns=0,
        publisher_zero_conditional_complete_returns=5,results=results,as_of="2021-03-31T21:00:00Z",
        ordinary_dividend_candidate_file=str(cash_source),source_dividend_values_preserved=True,
        actual_native_strategy_accounts=0,factor_analysis_calls=0,full_strategy_universe_ready=False,production_eligible=False))
    print("EVENT_COMPONENTS 5 explicit security histories, 10 native evaluations; strict cash remains unknown")


if __name__=="__main__":main()
