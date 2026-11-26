"""Find source pages for early HKD contracts; nothing is admitted before QA.

Where no ex-date is printed, an explicitly labelled registration deadline plus
the exchange T+2 rule is a local date reconstruction, never an issuer quote.
"""
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import re

import pandas as pd

from common import HERE, read, save, sha


def norm(text):
    return re.sub(r"[^a-zA-Z0-9]", "", text).lower()


def date_tokens(day):
    t=pd.Timestamp(day)
    return [norm(t.strftime("%-d%B%Y")),norm(t.strftime("%-d%b%Y"))]


def find_payment(text, ex):
    # Preserve source phrases for manual page QA rather than returning the
    # first arbitrary date in a financial report.
    pattern=r"(?:payable|will\s+be\s+paid|payment\s+date|paid\s+on)[\s\S]{0,100}?(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\s*\d\s*\d)"
    results=[]
    for m in re.finditer(pattern,text,re.I):
        day=datetime.strptime(m[1]+" "+m[2]+" "+re.sub(r"\s","",m[3]),"%d %B %Y").date().isoformat()
        if ex<day<str((pd.Timestamp(ex)+pd.Timedelta(days=120)).date()):
            results.append({"date":day,"phrase":m[0]})
    return results


def main():
    events=read(HERE.parent/"crypto_equity_dividend_cash_20261110_v15/event_catalog.json")
    forms=read(HERE/"primary_form_facts.json")
    inventory=read(HERE/"source_inventory.json")["selected_for_capture"]
    axis_path=read(HERE.parent/"crypto_equity_dividend_fx_20261110_v18/fx_source_admission.json")["source_HK_session_axis_path"]
    sessions=pd.read_csv(axis_path,index_col=0,parse_dates=True).index
    output=[]
    for event in events:
        symbol,ex=event["symbol"],event["date"]
        if symbol not in {"1299.HK","0388.HK","0941.HK","0001.HK","0700.HK"}:
            continue
        if any(f["symbol"]==symbol and f["ex_date"]==ex for f in forms):
            continue
        registration=str(sessions[sessions.get_loc(pd.Timestamp(ex))+1].date())
        money=Decimal(str(event["amount"]))
        candidates=[]
        for meta in inventory:
            if meta["symbol"]!=symbol or not str((pd.Timestamp(ex)-pd.Timedelta(days=120)).date()) <= meta["release_time_hk"][:10]<ex:
                continue
            file=HERE/"sources"/("hkex_"+symbol.split('.')[0]+"_"+Path(meta["url"]).stem)/"original.pdf"
            if not file.exists():
                continue
            pages=read(file.parent/"pages.json")
            reg_pages=[p for p in pages if "dividend" in p["text"].lower() and any(t in norm(p["text"]) for t in date_tokens(registration))]
            if not reg_pages:
                continue
            amounts=[]
            for page in pages:
                for m in re.finditer(r"(?:HK\$|HKD|Hong Kong dollars?)\s*([0-9]+(?:\.[0-9]+)?)|([0-9]+(?:\.[0-9]+)?)\s+(?:Hong Kong |HK)?cents?\s+per\s+(?:ordinary\s+)?share",page["text"],re.I):
                    amount=Decimal(m[1]) if m[1] else Decimal(m[2])/100
                    if amount==money and "dividend" in page["text"].lower():
                        amounts.append({"page":page["page"],"source_amount":m[0],"normalized_HKD":str(amount)})
            if not amounts:
                continue
            payments=[{**r,"page":p["page"]} for p in reg_pages for r in find_payment(p["text"],ex)]
            if not payments:
                payments=[{**r,"page":p["page"]} for p in pages if "dividend" in p["text"].lower() for r in find_payment(p["text"],ex)]
            dates=sorted({p["date"] for p in payments})
            ex_pages=[p["page"] for p in pages if any(t in norm(p["text"]) for t in date_tokens(ex)) and "dividend" in p["text"].lower()]
            candidates.append({"metadata":meta,"path":str(file),"sha256":sha(file),"registration_date_to_verify":registration,
                "registration_pages":[p["page"] for p in reg_pages],"amounts":amounts,"payment_candidates":payments,
                "unique_payment_dates":dates,"direct_ex_date_pages":ex_pages})
        output.append({"event":event,"status":"PENDING_SOURCE_PAGE_QA","candidates":candidates})
    save(HERE/"early_HKD_contract_candidates.json",output)
    for r in output:
        eligible=[c for c in r["candidates"] if len(c["unique_payment_dates"])==1]
        print(r["event"]["symbol"],r["event"]["date"],"eligible",len(eligible),[(c["metadata"]["title"][:30],c["unique_payment_dates"],c["registration_pages"]) for c in eligible[:2]])


if __name__=="__main__":
    main()
