"""Compose three legal identity histories through native supported input APIs."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"]="false"
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml

from backtest.loaders.equity_return_inputs import compose_reviewed_successor_quotes
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from backtest.loaders.local_loader import DataLoader
from common import HERE,STUDIES,read,save,sha


def csv(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    read(HERE/"price_integration_plan.json")
    prior=STUDIES/"us_pre2021_frozen_gap_inputs_20261111_v1"
    review=read(prior/"native_input_review.json")
    sources=yaml.safe_load(Path(review["bridge_path"]).read_text())["sources"]
    primary={r["symbol"].removesuffix(".US"):r for r in sources}
    identities=read(prior/"identity_review.json")
    cases=read(HERE/"runtime/event_inputs_v2/cases.json")
    out=HERE/"runtime/cohort_candidates_v2";out.mkdir(exist_ok=False)
    calendar=xcals.get_calendar("XNYS")
    expected=calendar.sessions_in_range("2019-01-01","2022-12-31")
    receipts=[]
    for symbol,old_label in (("APA","APA.US"),("VTRS","MYL.US")):
        c=cases[symbol];event=c["event"];new_id=event["legs"][0]["security_id"]
        old={**c["previous_quote"],"provider_symbol":old_label,"valid_from":"2019-01-01","valid_to":event["date"]}
        new={**c["end_quotes"][new_id],"provider_symbol":symbol+".US","valid_from":event["date"],"valid_to":"2023-01-01"}
        frame,receipt=compose_reviewed_successor_quotes(symbol+".US",old,new,event,sessions=expected,as_of="2023-01-10T22:00:00Z")
        file=out/(symbol+".csv");frame.to_csv(file,index_label="date")
        original=csv(primary[symbol]["path"])
        receipt.update(symbol=symbol,path=str(file),sha256=sha(file),additional_observed_dates=len(frame.index.difference(original.index)),
            original_post_conversion_rows_preserved=True,old_phase_single_source_NoAdjust=symbol=="APA",
            old_phase_overlapping_source_switched=symbol=="APA",account_identity_event_still_required=True)
        after=original.index[original.index>=pd.Timestamp(event["date"])]
        np.testing.assert_array_equal(frame.loc[after],original.loc[after])
        receipts.append(receipt)
    c=cases["HWM"];notice=next(r for r in read(prior/"runtime/sources_v1/receipts.json") if r["name"]=="HWM_approved_separation" and r["status"]=="captured")
    assert sha(notice["path"])==notice["sha256"]
    known=pd.Timestamp(notice["SEC_filing"]["acceptanceDateTime"])+pd.Timedelta(hours=1)
    share=c["previous_quote"]["share_class"]
    parts=[]
    for code,path,start,end in (("ARNC.US",c["previous_quote"]["source_path"],"2019-01-01","2020-04-01"),
                                ("HWM.US",primary["HWM"]["path"],"2020-04-01","2023-01-01")):
        parts.append(dict(provider_symbol=code,source_path=path,source_sha256=sha(path),issuer_cik="0000004281",
            share_class=share,quote_currency="USD",quantity_ratio=1,valid_from=start,valid_to=end,
            notice_known_at=known.isoformat(),effective_open=calendar.session_open("2020-04-01").isoformat(),notice_source=notice["url"]))
    frame,receipt=compose_ticker_lineage("HWM.US",parts,expected)
    file=out/"HWM.csv";frame.to_csv(file,index_label="date")
    old=csv(primary["HWM"]["path"])
    np.testing.assert_array_equal(frame.loc[old.index],old)
    receipt.update(symbol="HWM",path=str(file),sha256=sha(file),additional_observed_dates=len(frame.index.difference(old.index)),
        all_original_rows_preserved=True,distributed_ARNC_child_not_processed_or_set_to_zero=True,
        child_quote_after_boundary_is_different_issuer="0001790982",old_provider_code_after_boundary_excluded_from_parent=True)
    receipts.append(receipt)
    assert sum(r["additional_observed_dates"] for r in receipts)==1149
    replacements={r["symbol"]:dict(symbol=r["symbol"]+".US",type="csv",path=r["path"],columns={}) for r in receipts}
    sources=[replacements.get(r["symbol"].removesuffix(".US"),r) for r in sources]
    bridge=out/"bridge.yaml";bridge.write_text(yaml.safe_dump(dict(sources=sources),sort_keys=False))
    frames=DataLoader(config_path=bridge).fetch([r["symbol"] for r in sources],"2019-01-01","2022-12-31",interval="1D")
    assert len(frames)==505
    total=0;exceptions=[];availability={}
    decisions=pd.DatetimeIndex([d for d in calendar.sessions_in_range("2020-12-31","2022-11-30") if calendar.next_session(d).month!=d.month])
    for entry in sources:
        symbol=entry["symbol"];f=frames[symbol];original=csv(entry["path"])
        assert f.index.equals(original.index)
        np.testing.assert_allclose(f,original,rtol=0,atol=1e-12)
        total+=len(f)
        missing=expected.difference(f.index)
        if len(missing):exceptions.append(dict(symbol=symbol,first=str(f.index[0].date()),last=str(f.index[-1].date()),
            prefix=missing[missing<f.index[0]].strftime("%Y-%m-%d").tolist(),tail=missing[missing>f.index[-1]].strftime("%Y-%m-%d").tolist(),
            interior=missing[(missing>=f.index[0])&(missing<=f.index[-1])].strftime("%Y-%m-%d").tolist()))
        availability[symbol]=f.close.reindex(expected).gt(0).rolling(253,min_periods=253).sum().eq(253).reindex(decisions)
    panel=pd.DataFrame(availability,index=decisions);panel.astype(int).to_csv(out/"price_window_observations.csv",index_label="date")
    assert total==review["candidate_rows"]+1149==500244
    assert int(panel.iloc[0].sum())==500
    save(out/"receipts.json",receipts)
    save(HERE/"native_input_review.json",dict(original_members=505,native_local_loader_frames=505,candidate_rows=total,
        additional_observed_dates=1149,complete_structural_windows=sum(f.index.equals(expected) for f in frames.values()),
        remaining_quote_exception_symbols=len(exceptions),remaining_quote_exceptions=exceptions,
        restored_members=[r["symbol"] for r in receipts],other_member_sources_unchanged=502,
        initial_decision="2020-12-31",required_first_session="2020-01-02",consecutive_observations=253,
        initial_price_windows_available=int(panel.iloc[0].sum()),initial_windows_still_unavailable=panel.columns[~panel.iloc[0]].tolist(),
        covered_member_decision_cells=int(panel.to_numpy().sum()),total_member_decision_cells=int(panel.size),
        bridge_path=str(bridge),bridge_sha256=sha(bridge),receipts=str(out/"receipts.json"),
        total_return_inputs_ready=False,account_actions_resolved=False,factor_analysis_calls=0,actual_native_strategy_accounts=0,production_eligible=False))
    print("COMPLEX_NATIVE_INPUTS 505 frames",total,"rows; first price windows",int(panel.iloc[0].sum()),"of505",flush=True)


if __name__=="__main__":main()
