"""Keep source clocks, identifiers and native anchored-label inputs separate."""
from pathlib import Path
import json

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from backtest.loaders.base import validate_ohlc
from backtest.loaders.local_loader import DataLoader
from capture_sources import HERE,read,save,sha


def main():
    protocol=read(HERE/"protocol.json")
    old=HERE.parent/"us_pre2021_universe_inputs_20261111_v1"
    links=HERE.parent/"broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json"
    members={r["symbol"]:r for r in read(old/"members.json")["rows"]}
    verified=read(links)["members"]
    quotes={r["provider_symbol"]:r for r in read(HERE/"runtime/alias_quotes_v1/receipts.json")}
    original=read(HERE/"source_receipts.json")
    web=HERE/"runtime/sources/primary_web_capture.json"
    web_text=json.dumps(read(web),ensure_ascii=False)
    pdf=HERE/"runtime/sources/FB_native_document.json"
    pdf_text=read(pdf)["text"]
    assert read(pdf)["status"]=="ok" and "CUSIP" in pdf_text and "June 9" in pdf_text
    assert all(x in web_text for x in ("May 18, 2022","ELV","June 28","WLTW","January 10","CUSIP"))
    ball_index=HERE.parent/"broad_universe_source_audit_20261105_v1/sec_raw/0000009389/submissions.json"
    recent=read(ball_index)["filings"]["recent"]
    position=recent["accessionNumber"].index("0000009389-22-000010")
    assert recent["primaryDocument"][position]=="bll-20220427x8k.htm"
    ball_accepted=recent["acceptanceDateTime"][position]
    calendar=xcals.get_calendar("XNYS")
    days=calendar.sessions_in_range("2019-01-01","2022-12-31")
    bridges,review,source_files=[],[],{str(web):sha(web),str(pdf):sha(pdf),str(links):sha(links),str(ball_index):sha(ball_index)}
    for pair in protocol["aliases"]:
        anchor,provider=pair["anchor"],pair["provider"]
        assert anchor in members and members[anchor]["raw_source_cik"]==verified[provider]["issuer_cik"]
        assert verified[provider]["status"]=="HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED"
        if anchor in ("BLL","NLOK"):
            receipt=next(r for r in original if r["anchor"]==anchor and r["status"]=="original_issuer_facts_captured")
            assert sha(receipt["path"])==receipt["sha256"] and sha(receipt["text_path"])==receipt["text_sha256"]
            source_files[receipt["path"]]=receipt["sha256"]
            source_files[receipt["text_path"]]=receipt["text_sha256"]
        known=(pd.Timestamp(ball_accepted)+pd.Timedelta(hours=1) if anchor=="BLL" else
               pd.Timestamp(pair["published"]+" 23:59:59",tz="America/New_York").tz_convert("UTC")+pd.Timedelta(hours=1))
        effective=calendar.session_open(pd.Timestamp(pair["effective"]))
        assert known<effective
        quote=quotes[provider]
        assert quote["status"]=="captured" and sha(quote["path"])==quote["sha256"]
        frame=pd.read_csv(quote["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        assert frame.index.is_unique and frame.index.is_monotonic_increasing and frame.index.isin(days).all()
        assert np.isfinite(frame[["open","high","low","close","volume"]]).all().all()
        clean=validate_ohlc(frame.copy(),strategy="drop")
        missing=[str(d.date()) for d in days.difference(frame.index)]
        invalid=[str(d.date()) for d in frame.index.difference(clean.index)]
        bridges.append(dict(symbol=anchor+".US",type="csv",path=str(Path(quote["path"]).resolve()),columns={}))
        review.append(dict(anchor=anchor,provider_symbol=provider,issuer_cik=members[anchor]["raw_source_cik"],
            issuer_ticker_relation_verified=True,original_anchor_member_retained=True,
            historical_price_identity_fully_certified=False,
            source_publication_lead=pair["published"],evidence_known_at_model=str(known),
            actual_sec_acceptance=ball_accepted if anchor=="BLL" else None,effective_open=str(effective),
            source_clock_basis="SEC acceptance plus one hour" if anchor=="BLL" else "Issuer date-only publication, NY day end plus one hour",
            source_quote_sha256=quote["sha256"],provider_adjustment="Longbridge NoAdjust",
            source_rows=len(frame),missing_dates=missing,native_ohlc_invalid_dates=invalid,
            original_rows_preserved=True,complete_quote_window=not missing and not invalid,
            quantities_or_cash_changed=False,full_strategy_admission=False))
    bridge=HERE/"runtime/anchored_alias_bridge.yaml"
    bridge.write_text(yaml.safe_dump(dict(sources=bridges),sort_keys=False))
    loaded=DataLoader(config_path=bridge).fetch([r["symbol"] for r in bridges],"2019-01-01","2022-12-31",interval="1D")
    assert set(loaded)=={r["symbol"] for r in bridges}
    for source in bridges:
        expected=pd.read_csv(source["path"],index_col=0,parse_dates=True,float_precision="round_trip")
        expected=validate_ohlc(expected,strategy="drop")
        actual=loaded[source["symbol"]]
        assert actual.index.equals(expected.index)
        np.testing.assert_allclose(actual[["open","high","low","close","volume"]],expected[["open","high","low","close","volume"]],rtol=1e-14,atol=1e-12)
    save(HERE/"identity_review.json",dict(protocol_sha256=sha(HERE/"protocol.json"),relations=review,
        native_local_loader_frames=len(loaded),native_bridge_sha256=sha(bridge),source_files=source_files,
        source_restoration_is_not_a_future_trading_signal=True,
        complete_strategy_universe_ready=False,orders_submitted=0))
    print("IDENTITY_REVIEWED",len(review),"native local frames",len(loaded),
          "complete quote windows",sum(r["complete_quote_window"] for r in review),flush=True)


if __name__=="__main__":main()
