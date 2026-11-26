"""Admit annual consolidated CFO and independently filed December shares."""
from collections import Counter, defaultdict
from decimal import Decimal
import re

import pandas as pd

from backtest.loaders.hk_annual_cashflow_inputs import parse_december_ordinary_shares

from common import HERE,read,save,sha

CURRENCY = {"1928.HK":"USD","2313.HK":"CNY","0700.HK":"CNY"}
UNIT = {
    "HKD":r"HK\$\s*[’']?\s*(?:in\s+)?(?P<scale>millions?|thousands?|000|M)\b",
    "USD":r"US\$\s*[’']?\s*(?:in\s+)?(?P<scale>millions?|thousands?|000|M)\b",
    "CNY":r"RMB\s*[’']?\s*(?:in\s+)?(?P<scale>millions?|thousands?|000|M)\b",
}
CFO = re.compile(r"\bnet cash(?: flows?)?[^\n]{0,85}\boperating activities\b",re.I)
TITLE = re.compile(r"^consolidated\s+(?:statement(?:s)? of\s+cash flows?|cash flow\s+statement(?:s)?)",re.I)
CAPEX = re.compile(r"^(?:payments? for (?:the )?|(?:\([\d,.]+\) )?)"
    r"purchase(?: of|/prepayments for) (?:fixed assets|property,? plant and equipment)",re.I)
NUMBER = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?|[–—-]")


def numbers(text):
    result=[]
    for token in text.split():
        if not NUMBER.fullmatch(token):
            continue
        if token in ("–","—","-"):
            result.append((token,Decimal(0)))
        else:
            raw=token.replace(",","")
            value=Decimal("-"+raw[1:-1] if raw.startswith("(") else raw)
            result.append((token,value))
    return result


def expected_columns(lines,year,symbol):
    pair=rf"\b{year}\b[^0-9]{{0,35}}\b{year-1}\b"
    headers=[line for line in lines if re.search(pair,line)]
    if not headers:
        for i in range(len(lines)-1):
            candidate=" ".join(lines[i:i+5])
            if len(candidate)<170 and re.search(pair,candidate):
                headers.append(candidate)
    if not headers:
        raise ValueError("Current and prior fiscal-year columns could not be verified")
    # The CK Hutchison 2025 report displays a convenience USD value before the
    # statement labels and three years of HKD values after those labels.
    if symbol=="0001.HK" and any(re.search(rf"\b{year-2}\b",line) for line in headers):
        return 3
    return 2


def group_values(suffix,expected):
    tokens=numbers(suffix)
    if len(tokens)==expected+1 and re.fullmatch(r"\d{1,2}",tokens[0][0]):
        tokens=tokens[1:]
    if len(tokens)!=expected:
        raise ValueError(f"Expected {expected} monetary columns, found {len(tokens)}")
    return tokens


def cashflow(record):
    symbol,year=record["symbol"],record["year"]
    currency=CURRENCY.get(symbol,"HKD")
    for page in record["selected_pages"]:
        if not page["consolidated_cashflow_header"] or not page["operating_line_count"]:
            continue
        lines=page["text"].splitlines()
        headings=[l for l in lines if TITLE.search(l)]
        if not headings:
            continue
        matches=[(l,CFO.search(l)) for l in lines if CFO.search(l)]
        if len(matches)!=1:
            continue
        line,m=matches[0]
        try:
            columns=expected_columns(lines,year,symbol)
            unit=re.search(UNIT[currency]," ".join(lines),re.I)
            if unit is None and currency=="HKD" and "expressed in hong kong dollars" in page["text"].casefold():
                unit=re.search(r"\$\s*(?P<scale>millions?|thousands?)",page["text"],re.I)
            if unit is None:
                raise ValueError("Expected statement currency/scale is absent")
            scale=10**6 if unit["scale"].lower().startswith("m") else 10**3
            value=group_values(line[m.end():],columns)[0][1]*scale
        except ValueError:
            continue
        if "for the year ended" not in " ".join(lines).casefold() and not re.search(r"Years? ended",page["text"],re.I):
            # Some issuers put period wording in a centered row and the
            # exact current/prior-year column identifiers remain mandatory.
            fiscal_header_mode="explicit_annual_columns"
        else:
            fiscal_header_mode="annual_header_and_columns"
        proof=dict(page=page["page"],line=line,currency=currency,unit_line=unit[0],scale=scale,
                   cfo=str(value),fiscal_header_mode=fiscal_header_mode,
                   capex=None,capex_scope="cash_capex_line_not_admitted")
        for index,row in enumerate(lines):
            match=CAPEX.match(row)
            if not match:
                continue
            # Include a wrapping description before classifying the payment.
            end=index+1
            while end<min(index+3,len(lines)) and not numbers(" ".join(lines[index:end])[match.end():]):
                end+=1
            evidence=" ".join(lines[index:end])
            rest=evidence[match.end():]
            try:
                cap=group_values(rest,columns)[0][1]
            except ValueError:
                continue
            if cap>0:
                continue
            broad=bool(re.search(r"investment propert|right.of.use|intangible|land use",evidence,re.I))
            label="broad_combined_asset_purchase" if broad else ("fixed_assets_cash" if "fixed assets" in evidence.casefold() else "cash_pp_and_e")
            proof.update(capex=str(-cap*scale),capex_scope=label,capex_line=evidence)
            break
        return proof
    raise ValueError("No main consolidated cash-flow row passed the currency and period checks")


def main():
    runtime=HERE/"runtime"
    protocol=read(HERE/"protocol.json")
    candidates=defaultdict(list)
    for folder in sorted(runtime.glob("statements_*")):
        for receipt in read(folder/"captures.json"):
            if receipt["status"]!="pages_captured":
                continue
            assert sha(receipt["evidence_file"])==receipt["evidence_sha256"]
            candidates[receipt["symbol"],receipt["year"]].append(receipt)
    share={}
    for folder in sorted(runtime.glob("shares_*")):
        for receipt in read(folder/"captures.json"):
            key=receipt["symbol"],receipt["year"]
            assert key not in share
            share[key]=receipt
    results=[]
    counts=Counter()
    for symbol in protocol["intake_symbols"]:
        for year in protocol["fiscal_years"]:
            key=symbol,year
            row=dict(symbol=symbol,fiscal_year=year,status="unknown")
            old=share.get(key)
            if old is None or old["status"]!="captured":
                row["reason"]="missing_december_share_return"
                results.append(row)
                counts[row["reason"]]+=1
                continue
            assert sha(old["pdf"])==old["sha256"] and sha(old["pages"])==old["pages_sha256"]
            assert old["publication"]["stock_code"]==symbol[:-3].zfill(5)
            try:
                data=" ".join(x["text"] for x in read(old["pages"]))
                share_count=parse_december_ordinary_shares(data,symbol=symbol,fiscal_year=year)
            except ValueError as exc:
                row["reason"]=str(exc)
                counts[row["reason"]]+=1
                results.append(row)
                continue
            parsed=[]
            failures=[]
            for receipt in candidates[key]:
                try:
                    evidence=read(receipt["evidence_file"])
                    parsed.append((receipt,cashflow(evidence)))
                except ValueError as exc:
                    failures.append(str(exc))
            if not parsed:
                row["reason"]="no_admitted_cashflow_statement"
                row["details"]=failures
                counts[row["reason"]]+=1
                results.append(row)
                continue
            comparable={(c["currency"],c["cfo"]) for _,c in parsed}
            if len(comparable)>1:
                row["reason"]="conflicting_versions_without_historical_revision_resolution"
                counts[row["reason"]]+=1
                results.append(row)
                continue
            receipt,proof=min(parsed,key=lambda x:x[0]["publication"]["release_utc"])
            if len({(c["capex"],c["capex_scope"]) for _,c in parsed})>1:
                proof=dict(proof,capex=None,capex_scope="capex_version_conflict")
            asof=max(pd.Timestamp(r["publication"]["release_utc"]) for r in (receipt,old))+pd.Timedelta(hours=protocol["filing_delay_hours"])
            row.update(status="admitted_issuer_year",available_at=asof.isoformat(),cashflow=proof,
                       ordinary_shares=share_count,annual_source=receipt,shares_source=old,
                       candidate_versions=len(candidates[key]),consistent_versions=len(parsed))
            counts["admitted"]+=1
            counts[proof["capex_scope"]]+=1
            results.append(row)
    save(HERE/"admitted_statements.json",dict(protocol_sha256=sha(HERE/"protocol.json"),rows=results,counts=dict(counts),
         historical_api_vintage_certified=False,portfolio_return_evidence=False))
    print(dict(counts),flush=True)


if __name__=="__main__":
    main()
