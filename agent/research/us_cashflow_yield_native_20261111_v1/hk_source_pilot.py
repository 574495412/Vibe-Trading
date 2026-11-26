"""Review two original HK annual statements and a common historical formation date."""
from decimal import Decimal
from pathlib import Path
import json
import os
import re

import exchange_calendars as xcals
import pandas as pd
import yaml
from pypdfium2 import PdfDocument

from common import HERE, read, save, sha

DAY="2023-04-28"
HK=HERE.parent/"equity_exposure_attribution_native_20261111_v1"


def pages(path, numbers):
    doc=PdfDocument(str(path))
    result={}
    for n in numbers:
        page=doc[n-1]
        view=page.get_textpage()
        result[n]=" ".join(view.get_text_range().split())
        view.close()
        page.close()
    doc.close()
    return result


def main():
    stage=HERE/"runtime/source_material"
    downloads=read(stage/"hk_pilot_downloads.json")
    tencent=downloads[-1]
    assert tencent["hkex_record"]["stock_code"]=="00700"
    assert sha(tencent["hkex_index"])==tencent["hkex_index_sha256"]
    annual_study=HERE.parent/"hk_annual_quality_native_20261111_v1"
    ck=read(annual_study/"runtime/sources_v1/0001.HK/10633657/receipt.json")
    input_file=HK/"runtime/inputs_HK_v1/prepared.json"
    item=read(input_file)["markets"]["HK"]
    cfg=read(item["base_config"])
    assert sha(item["base_config"])==item["base_config_sha256"]
    bridge=Path(item["bridge"])
    assert sha(bridge)==item["bridge_sha256"]
    quotes={r["symbol"]:r["path"] for r in yaml.safe_load(bridge.read_text())["sources"]}
    cal=xcals.get_calendar("XHKG",start="2023-04-27",end="2023-05-03")
    signal_time=cal.session_close(pd.Timestamp(DAY))+pd.Timedelta(minutes=5)
    assert signal_time<cal.session_open(cal.next_session(pd.Timestamp(DAY)))
    rows=[]
    cases=(
        ("0001.HK", ck, (24,87), "HKD", "HK$", "56,714", "23,885", "3,830,044,500",
         r"Purchase of fixed assets \(23,885\)", ck["release_utc"]),
        ("0700.HK", tencent, (141,245), "CNY", "RMB", "146,091", "22,679", "9,568,738,935",
         r"Purchase of property, plant and equipment, construction in progress and investment properties \(22,679\)",
         tencent["hkex_record"]["release_utc"]),
    )
    os.environ["VIBE_TRADING_ALLOWED_FILE_ROOTS"]=",".join((str(stage),str(annual_study)))
    from src.tools.doc_reader_tool import read_document

    for symbol,source,(cash_page,share_page),currency,unit,cfo,capex,shares,capex_line,released in cases:
        pdf=Path(source["path"])
        assert sha(pdf)==source["sha256"]
        text=pages(pdf,(cash_page,share_page))
        cash=text[cash_page]
        share=text[share_page]
        assert "31 December 2022" in cash and unit in cash
        assert re.search(r"Net cash (?:flows generated from|from) operating activities "+cfo,cash,re.I)
        assert re.search(capex_line,cash,re.I)
        assert re.search(r"At 31 December 2022 "+shares,share,re.I)
        known=pd.Timestamp(released)+pd.Timedelta(hours=1)
        assert known<signal_time
        raw_quote=Path(quotes[symbol])
        assert sha(raw_quote)==item["input_hashes"][str(raw_quote)]
        data=pd.read_csv(raw_quote,index_col=0,dtype={"close":"string"})
        close=Decimal(data.loc[DAY,"close"])
        share_count=Decimal(shares.replace(",",""))
        assert close>0 and share_count>0
        assert not any(e["symbol"]==symbol and e["kind"]=="split" and "2022-12-31"<e["date"]<=DAY
                       for e in cfg["hk_corporate_actions"])
        fx=None
        rate=Decimal(1)
        if currency=="CNY":
            fx=max((r for r in cfg["hk_dividend_fx_observations"] if r["currency"]=="CNY" and r["known_date"]<DAY),
                   key=lambda r:r["date"])
            assert sha(fx["source_path"])==fx["source_sha256"]
            rate=Decimal(fx["raw_hkd_per_usd"])/Decimal(fx["raw_cny_per_usd"])
            assert rate==Decimal(fx["hkd_per_unit_decimal"])
        value=close*share_count
        cash_hkd=Decimal(cfo.replace(",",""))*Decimal(10**6)*rate
        capex_hkd=Decimal(capex.replace(",",""))*Decimal(10**6)*rate
        disclosure_receipts=[]
        for n in (cash_page,share_page):
            out=stage/f"hk_{symbol}_{n}_native_page.json"
            record=json.loads(read_document(str(pdf),pages=str(n)))
            assert record["status"]=="ok",(symbol,n,record.get("error"))
            save(out,record)
            disclosure_receipts.append(dict(page=n,path=str(out),sha256=sha(out)))
        rows.append(dict(symbol=symbol,source_url=source["url"],original_pdf=str(pdf),source_sha256=source["sha256"],
                         native_pages=disclosure_receipts,published_utc=released,known_at_model=known.isoformat(),
                         fiscal_year_end="2022-12-31",formation=DAY,formation_clock=signal_time.isoformat(),
                         cash_currency=currency,fx=fx,reported_year_end_shares=str(share_count),
                         nominal_hkd_close=str(close),quote_path=str(raw_quote),quote_sha256=sha(raw_quote),
                         hkd_market_equity_proxy=str(value),ocf_hkd=str(cash_hkd),reported_capex_hkd=str(capex_hkd),
                         capex_scope=("Purchase of fixed assets" if symbol=="0001.HK"
                                      else "Combined PP&E, construction in progress and investment properties"),
                         observed_operating_cash_yield=str(cash_hkd/value),
                         hk_fixed_asset_cashflow_yield=(str((cash_hkd-capex_hkd)/value) if symbol=="0001.HK" else None),
                         us_pp_and_e_definition_exactly_comparable=False))
    universe=HERE.parent/"hk_expansion_rd_20261107_v2/universe.json"
    history=read(universe)
    assert history["as_of"]=="2019-12-31" and len(history["members"])==50
    save(HERE/"hk_cashflow_source_pilot.json",dict(rows=rows,coverage="2 issuer-years",
        complete_universe_panel=False,factor_analysis_calls=0,native_strategy_benches=0,
        hk_historical_universe=dict(path=str(universe),sha256=sha(universe),anchor=history["as_of"],members=len(history["members"]))))
    print("HK_PILOT",[(row["symbol"],row["observed_operating_cash_yield"]) for row in rows],flush=True)


if __name__=="__main__":
    main()
