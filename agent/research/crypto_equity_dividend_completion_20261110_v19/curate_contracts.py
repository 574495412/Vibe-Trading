"""Reconcile issuer fields; draft facts remain separate from native admission."""
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re

from common import HERE, read, save, sha


def source(form, roles):
    path=Path(form["local_path"])
    pages=read(path.parent/"pages.json")
    needed={1}
    for page in pages:
        if "Payment date" in page["text"]:
            needed.add(page["page"])
            # Include the following page when the labelled value crosses a footer.
            if page["page"]<len(pages) and not re.search(r"Payment date\s+\d",page["text"]):
                needed.add(page["page"]+1)
    return {"url":form["url"],"path":str(path),"sha256":form["sha256"],"pages":sorted(needed),
            "release_time_hk":form["release_time_hk"],"document_date":form["document_date"],"known_date":form["known_date"],"roles":roles}


def parse_day(raw):
    raw=re.sub(r"^(\d)\s+(\d)\s+",r"\1\2 ",raw)
    raw=re.sub(r"(\d)(st|nd|rd|th)\b",r"\1",raw)
    raw=re.sub(r"20\s+(\d)\s*(\d)",r"20\1\2",raw)
    raw=raw.replace(",", " ")
    return datetime.strptime(" ".join(raw.split()),"%d %B %Y").date().isoformat()


def main():
    forms=read(HERE/"primary_form_facts.json")
    assert not read(HERE/"form_parse_receipt.json")["errors"]
    events=read(HERE.parent/"crypto_equity_dividend_cash_20261110_v15/event_catalog.json")
    facts,unresolved=[],[]
    for event in events:
        if event["symbol"] in {"0939.HK","1398.HK","3988.HK","2800.HK"}:
            continue
        if event["symbol"]=="0005.HK" and event["date"]=="2024-05-09":
            unresolved.append({"event_id":event["event_id"],"reason":"ordinary/special components and combined HKD table require explicit source reconciliation"})
            continue
        matching=[f for f in forms if f["symbol"]==event["symbol"] and f["ex_date"]==event["date"] and f["dividend_nature"].lower()=="ordinary"]
        if not matching:
            unresolved.append({"event_id":event["event_id"],"reason":"no exact ordinary form; earlier narrative or date revision still required"})
            continue
        periods={f["period_key"] for f in matching}
        if len(periods)!=1:
            unresolved.append({"event_id":event["event_id"],"reason":"ambiguous reporting-period/component identity","periods":sorted(periods)})
            continue
        chain=[f for f in forms if f["period_key"] in periods]
        final=[f for f in chain if f["default_payment"] and f["default_payment"]["currency"]=="HKD"]
        if not final:
            unresolved.append({"event_id":event["event_id"],"reason":"no evidenced final HKD amount"})
            continue
        latest=max(final,key=lambda f:(f["known_date"],f["release_time_hk"]))
        amount=latest["default_payment"]["per_share_decimal"]
        assert abs(Decimal(amount)-Decimal(str(event["amount"])))<Decimal("0.000001"),event["event_id"]
        declared=latest["declared"]
        prior=[f for f in matching if f["known_date"]<event["date"] and f["declared"]["currency"]==declared["currency"]
               and Decimal(f["declared"]["per_share_decimal"])==Decimal(declared["per_share_decimal"])]
        assert prior,event["event_id"]
        initial=min(prior,key=lambda f:(f["known_date"],f["release_time_hk"]))
        fixed=min([f for f in final if Decimal(f["default_payment"]["per_share_decimal"])==Decimal(amount)],key=lambda f:(f["known_date"],f["release_time_hk"]))
        payment=[f for f in chain if f["payment_date"]==latest["payment_date"] and f["known_date"]<=f["payment_date"]]
        assert payment and latest["payment_date"],event["event_id"]
        pay=min(payment,key=lambda f:(f["known_date"],f["release_time_hk"]))
        if declared["currency"]=="HKD":
            assert declared["per_share_decimal"]==amount and fixed["known_date"]<event["date"]
        else:
            ratio=Decimal(amount)/Decimal(declared["per_share_decimal"])
            assert (Decimal(6)<ratio<Decimal(10)) if declared["currency"]=="USD" else (Decimal('.5')<ratio<Decimal(2))
        chosen={}
        for form,role in [(initial,"known declaration / actual ex-date"),(pay,"issuer payment timetable"),(fixed,"first exact final HKD amount")]:
            if form["sha256"] not in chosen:
                chosen[form["sha256"]]=source(form,[role])
            else:
                chosen[form["sha256"]]["roles"].append(role)
        conversion_date=None
        conversion_status="not stated by selected table; no fixing day invented"
        if declared["currency"]=="USD":
            pages=read(Path(fixed["local_path"]).parent/"pages.json")
            text=" ".join(" ".join(p["text"].split()) for p in pages)
            m=re.search(r"were converted[\s\S]{0,450}?on\s+(\d{1,2}\s+[A-Z][a-z]+\s+20\d{2})",text)
            if m:
                conversion_date=parse_day(m[1])
                assert conversion_date<=fixed["known_date"]
                conversion_status="actual forward-rate fixing day stated in final issuer notice"
                chosen[fixed["sha256"]]["pages"]=sorted(set(chosen[fixed["sha256"]]["pages"])|{p["page"] for p in pages if "were converted" in " ".join(p["text"].split())})
                chosen[fixed["sha256"]]["roles"].append("actual forward-rate fixing day")
            else:
                conversion_status="fixing day not extracted; source completeness remains explicit"
        revision_dates=sorted({f["ex_date"] for f in chain if f["ex_date"]})
        fact={"event_id":event["event_id"],"symbol":event["symbol"],"ex_date":event["date"],"old_hkd_per_share":event["amount"],
            "declared_currency":"CNY" if declared["currency"]=="RMB" else declared["currency"],
            "declared_per_share_decimal":declared["per_share_decimal"],"final_hkd_per_share_decimal":amount,
            "announcement_date":initial["known_date"],"payment_notice_date":pay["known_date"],"pay_date":latest["payment_date"],
            "final_amount_known_date":fixed["known_date"],"actual_conversion_date":conversion_date,
            "actual_conversion_date_status":conversion_status,
            "ex_date_versions":revision_dates,"source_notice_type":"issuer cash-dividend form revision chain",
            "default_cash_scenario":"Hong Kong counter, cash/HKD; no optional currency or scrip election assumed",
            "actual_broker_credit_and_tax_identity":"UNKNOWN","sources":list(chosen.values()),
            "visual_qa":"PENDING","native_admission":"NOT_ADMITTED_PENDING_SOURCE_QA",
            "all_revisions":[{"known_date":f["known_date"],"ex_date":f["ex_date"],"declared":f["declared"],
                "default_payment":f["default_payment"],"pay_date":f["payment_date"],"url":f["url"]} for f in sorted(chain,key=lambda f:(f["known_date"],f["release_time_hk"]))]}
        facts.append(fact)
    # Fund notices have per-unit amounts. API effect_date can describe a later
    # upload/migration; preserve it independently from the dated PDF.
    inventory=read(HERE/"trahk_distribution_inventory.json")
    fund=[]
    date_pattern=r"(\d(?:\s*\d)?(?:st|nd|rd|th)?\s+[A-Z][a-z]+\s+20\s*\d\s*\d)"
    for meta in inventory:
        path=HERE/"sources"/("trahk_"+Path(meta["url"]).stem)/"original.pdf"
        pages=read(path.parent/"pages.json")
        text=" ".join(" ".join(p["text"].split()) for p in pages)
        # Retain the original PDF/text; this observed extraction split is only
        # normalized while reading the labelled 2018 payment date.
        text=text.replace("M ay", "May")
        money=re.search(r"dividend per unit is\s+HK\$\s*([0-9.]+)",text,re.I)
        if not money:
            continue
        amount=money[1].rstrip('.')
        ex=re.search(r"Ex\.\s*Dividend Date is\s+"+date_pattern,text)
        pay=re.search(r"distribution payable date is\s+"+date_pattern,text,re.I)
        assert ex and pay,path
        ex,pay=parse_day(ex[1]),parse_day(pay[1])
        notice_date=datetime.strptime(Path(meta["url"]).stem[:8],"%Y%m%d").date().isoformat()
        # A filename is not sufficient alone: verify its date in the signed PDF.
        t=datetime.fromisoformat(notice_date)
        signature=re.sub(r"[^a-z0-9]","",t.strftime("%-d%B%Y").lower())
        assert signature in re.sub(r"[^a-z0-9]","",text.lower()),path
        event=next(e for e in events if e["symbol"]=="2800.HK" and e["date"]==ex)
        assert Decimal(amount)==Decimal(str(event["amount"])) and notice_date<ex<=pay
        contract_pages=[p["page"] for p in pages if "dividend per unit is" in " ".join(p["text"].split()).lower()]
        known_date=max(notice_date,meta["document_date"])
        fund.append({"event_id":event["event_id"],"symbol":"2800.HK","ex_date":ex,"old_hkd_per_share":event["amount"],
            "declared_currency":"HKD","declared_per_share_decimal":amount,"final_hkd_per_share_decimal":amount,
            "announcement_date":known_date,"payment_notice_date":known_date,"pay_date":pay,"final_amount_known_date":known_date,
            "actual_conversion_date":None,"source_notice_type":"issuer ETF per-unit cash distribution notice",
            "issuer_API_effect_date":meta["document_date"],"PDF_signature_date":notice_date,
            "publication_clock_status":"issuer calendar day, conservatively later of PDF and API dates" if known_date<ex else "PENDING_INDEPENDENT_PUBLICATION_EVIDENCE",
            "default_cash_scenario":"HKD counter per fund unit; no RMB counter assumed","actual_broker_credit_and_tax_identity":"UNKNOWN",
            "sources":[{"url":meta["url"],"path":str(path),"sha256":sha(path),"pages":contract_pages,"roles":["amount / actual ex-date / issuer payable date"]}],
            "visual_qa":"PENDING","native_admission":"NOT_ADMITTED_PENDING_SOURCE_QA"})
    assert len(fund)==17
    facts+=fund
    save(HERE/"draft_event_facts.json",facts)
    save(HERE/"unresolved_event_inventory.json",unresolved)
    print({"draft_events":len(facts),"symbols":dict(Counter(f["symbol"] for f in facts)),"unresolved_nonbank_nonETF":len(unresolved),
           "ETF_publication_exceptions":[f["event_id"] for f in fund if f["publication_clock_status"].startswith("PENDING")]})


if __name__=="__main__":
    main()
