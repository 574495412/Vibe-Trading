"""Bind three actual 1:1 events to immutable real quotes and source clocks."""
from pathlib import Path
import pandas as pd
import numpy as np
import exchange_calendars as xcals
import yaml

from backtest.engines.global_equity import GlobalEquityEngine
from backtest.loaders.base import validate_ohlc
from common import HERE,ROOT,read,save,sha


def main():
    protocol = read(HERE / "protocol.json")
    source = Path(protocol["source_study"])
    assert sha(source / "event_book.json") == protocol["source_event_book_sha256"]
    books = {r["symbol"]:r for r in read(source / "event_book.json")["events"]}
    corpus = read(source / "runtime/filings_v1/receipts.json")
    successor, = read(source / "runtime/successor_registration_v1/receipts.json")
    discovery = next(r for r in corpus if r["role"] == "original_linked_news_exhibit" and "DISCA" in r["symbols"])
    assert "April 8, 2022" in Path(discovery["text_path"]).read_text()
    assert "Monday, April 11" in Path(discovery["text_path"]).read_text()
    quote_review = read(source.parent / "us_pre2021_quote_reconciliation_20261111_v1/cohort_candidate_review.json")
    original = yaml.safe_load(Path(quote_review["bridge_path"]).read_text())
    parents = {r["symbol"]:r for r in original["sources"]}
    children = {r["symbol"]:r for r in read(source / "runtime/successor_quotes_v2/receipts.json")}
    calendar = xcals.get_calendar("XNYS")
    out = HERE / "runtime/inputs_v1"
    out.mkdir(exist_ok=False)
    cases = {}
    for parent,child,processing,old_cik,new_cik,old_class,new_class in (
        ("HFC","DINO","2022-03-15","0000048039","0001915657","HFC common stock, $0.01 par","HF Sinclair common stock, $0.01 par"),
        ("DISCA","WBD","2022-04-11","0001437107","0001437107","Discovery Series A common stock","WBD common stock"),
        ("DISCK","WBD","2022-04-11","0001437107","0001437107","Discovery Series C common stock","WBD common stock")):
        row = books[parent]
        completion = successor if parent == "HFC" else discovery
        assert sha(completion["path"]) == completion["sha256"]
        published = (pd.Timestamp(successor["SEC_filing"]["acceptanceDateTime"]) if parent == "HFC" else
                     pd.Timestamp("2022-04-08 23:59:59",tz="America/New_York").tz_convert("UTC"))
        available = published + pd.Timedelta(hours=1)
        assert available < calendar.session_open(processing)
        clock_model = ("SEC 8-K12B acceptance plus one hour" if parent == "HFC" else
            "Original April8 issuer news date modeled at NY day-end plus one hour; current-copy vintage and historical dissemination uncertified")
        event = dict(symbol=parent+".US",child=child+".US",kind="merger",date=processing,legal_date=row["legal_date"],
            last_trade_date=row["last_observed_quote"],amount=0.,ratio=1.,source=row["source"],
            completion_source=completion["url"],stock_entitlement_source=row["source"],
            stock_entitlement_id=parent+"-"+processing+"-one-to-one-common",
            us_sourced_stock_successor_contract=True,old_issuer_cik=old_cik,new_issuer_cik=new_cik,
            old_share_class=old_class,new_share_class=new_class,old_security_type="common_stock",new_security_type="common_stock",
            quote_currency="USD",completion_confirmed=True,completion_published_at=published.isoformat(),
            completion_available_at=available.isoformat(),availability_source=completion["url"],availability_model=clock_model,
            broker_delivery_certified=False,stock_delivery_model="effective_session_then_native_liquidation")
        all_sessions = calendar.sessions_in_range("2022-02-01","2022-05-01")
        at = all_sessions.get_loc(pd.Timestamp(processing))
        days = all_sessions[at-5:at+5]
        folder = out / parent
        folder.mkdir()
        sources, hashes = [], {}
        for symbol,metadata in ((parent,dict(path=parents[parent+".US"]["path"],sha256=sha(parents[parent+".US"]["path"]))),(child,children[child])):
            assert sha(metadata["path"]) == metadata["sha256"]
            frame = pd.read_csv(metadata["path"],index_col=0,parse_dates=True,float_precision="round_trip").loc[days[0]:days[-1]].copy()
            required = days[days < pd.Timestamp(processing)] if symbol == parent else days[days >= pd.Timestamp(processing)]
            assert required.isin(frame.index).all()
            validate_ohlc(frame,strategy="raise")
            assert np.isfinite(frame.to_numpy()).all()
            frame["calibration_signal"] = 1. if symbol == parent else 0.
            file = folder / (symbol + ".csv")
            frame.to_csv(file,index_label="date")
            sources.append(dict(symbol=symbol+".US",type="csv",path=str(file),columns={"calibration_signal":"calibration_signal"}))
            hashes[str(file)] = sha(file)
        bridge = folder / "bridge.yaml"
        bridge.write_text(yaml.safe_dump(dict(sources=sources),sort_keys=False))
        cfg = dict(start_date=str(days[0].date()),end_date=str(days[-1].date()),evaluation_start_date=str(days[1].date()),
            source="local",interval="1D",codes=[parent+".US",child+".US"],initial_cash=protocol["initial_cash"],
            position_adjustment="rebalance",leverage=1,us_cash_account=True,us_whole_shares=True,us_complete_buy_allocation=True,
            us_unknown_cash_claim_value="gross",us_commission=protocol["commission_standard"],
            us_minimum_fee=protocol["minimum_fee_standard"],slippage_us=protocol["slippage_standard"],
            us_settlement_dates=[str(d.date()) for d in all_sessions],
            rebalance_mask=[str(days[1].date())],us_corporate_actions=[event])
        GlobalEquityEngine(cfg,market="us")
        save(folder / "base_config.json",cfg)
        cases[parent] = dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(folder/"base_config.json"),
            base_config_sha256=sha(folder/"base_config.json"),input_hashes=hashes,event=event,
            source_quote_paths={s:parents[s+".US"]["path"] if s == parent else children[s]["path"] for s in (parent,child)},
            source_completion_sha256=completion["sha256"],source_entitlement_sha256=row["source_sha256"])
    owners = [ROOT/p for p in ("agent/backtest/engines/stock_successor.py","agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/base.py","agent/backtest/engines/global_equity.py","agent/backtest/loaders/local_loader.py")]
    save(out / "prepared.json",dict(cases=cases,protocol_sha256=sha(HERE/"protocol.json"),
        source_owner_sha256={str(p):sha(p) for p in owners},source_event_book_sha256=sha(source/"event_book.json"),
        no_new_alpha_or_profit_hypothesis=True,full_strategy_universe_ready=False))
    print("PREPARED_SOURCE_SUCCESSOR_CASES",len(cases),"24 native account variants",flush=True)


if __name__ == "__main__": main()
