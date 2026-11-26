"""Native source composition and loader readback; retain the complete membership."""
import os
os.environ["VIBE_TRADING_DATA_CACHE"]="false"
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals

from backtest.loaders.local_loader import DataLoader
from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage
from common import HERE, STUDIES, read, save, sha


def csv(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    plan=read(HERE/"input_integration_plan.json")
    identities=read(HERE/"identity_review.json")
    identity={r["symbol"]:r for r in identities["original_cover_reviews"]}
    names=identities["seven_conditional_price_repairs"]
    assert set(names)==set(plan["repairs"])
    assert all(identity[s]["exact_context_cik_class_linked"] for s in names)
    previous=read(STUDIES/"us_pre2021_terminal_events_20261111_v1/cohort_extension.json")
    sources=yaml.safe_load(Path(previous["bridge_path"]).read_text())["sources"]
    primary={r["symbol"].removesuffix(".US"):r for r in sources}
    candidates={r["symbol"]:r for r in read(HERE/"frozen_source_comparison.json")["rows"] if r.get("path")}
    yahoo={r["symbol"]:r for r in read(HERE/"native_yahoo_replay.json")["rows"] if r.get("path")}
    old_alts=read(STUDIES/"us_pre2021_security_continuity_20261111_v1/runtime/window_gap_review_v1/comparisons.json")
    aep=next(r for r in old_alts if r["symbol"]=="AEP")
    assert sha(aep["path"])==aep["sha256"]
    calendar=xcals.get_calendar("XNYS")
    all_days=calendar.sessions_in_range("2019-01-01","2022-12-31")
    needed=all_days[all_days>=pd.Timestamp("2020-01-02")]
    out=HERE/"runtime/cohort_candidates_v1"
    out.mkdir(exist_ok=False)
    receipts=[]
    # Full single-source NoAdjust alternative is preserved as a coherent OHLCV set.
    frame=csv(aep["path"])
    assert frame.index.equals(all_days)
    file=out/"AEP.csv";frame.to_csv(file,index_label="date")
    receipts.append(dict(symbol="AEP",path=str(file),sha256=sha(file),source_path=aep["path"],source_sha256=aep["sha256"],
        mode="whole_original_native_NoAdjust_alternate",additional_sessions=len(frame.index.difference(csv(primary["AEP"]["path"]).index)),
        previous_complete_frame_retained=True,source_values_preserved=True))
    # Interior source repairs only add absent sessions, never overwrite observed rows.
    old=csv(primary["CBOE"]["path"]);holes=all_days.difference(old.index)
    assert len(holes)==4 and holes.isin(csv(candidates["CBOE"]["path"]).index).all()
    frame=pd.concat([old,csv(candidates["CBOE"]["path"]).loc[holes]]).sort_index()
    assert frame.index.equals(all_days)
    np.testing.assert_array_equal(frame.loc[old.index].to_numpy(),old.to_numpy())
    file=out/"CBOE.csv";frame.to_csv(file,index_label="date")
    receipts.append(dict(symbol="CBOE",path=str(file),sha256=sha(file),source_path=candidates["CBOE"]["path"],
        source_sha256=candidates["CBOE"]["sha256"],mode="add_four_absent_sessions_only",additional_sessions=4,
        added_dates=holes.strftime("%Y-%m-%d").tolist(),all_original_rows_preserved=True))
    for symbol,boundary,notice,published in (
        ("BKR","2021-12-07","BKR_transfer_prior",None),
        ("EVRG","2022-12-28","EVRG_transfer","2022-12-23"),
        ("HON","2021-05-11","HON_transfer","2021-04-30"),
        ("LUMN","2020-09-18","LUMN_rename","2020-09-14"),
        ("XRX","2021-09-21","XRX_exchange_mapping","2021-09-17")):
        source=yahoo[symbol] if symbol=="XRX" else candidates[symbol]
        evidence=identities["notices"][notice]
        assert sha(evidence["path"])==evidence["sha256"]
        if published:
            known=(pd.Timestamp(published+" 23:59:59",tz="America/New_York")+pd.Timedelta(hours=1)).tz_convert("UTC")
            model="Publisher date at NY day-end plus one hour; historical copy/dissemination uncertified"
        else:
            known=pd.Timestamp(evidence["SEC_filing"]["acceptanceDateTime"])+pd.Timedelta(hours=1)
            model="Exact SEC acceptance plus one hour; not broker or historical-feed certification"
        share_class=identity[symbol]["matching_contexts"][0]["titles"][0]
        segments=[]
        for path,digest,start,end in ((source["path"],source["sha256"],"2020-01-02",boundary),
                                      (primary[symbol]["path"],sha(primary[symbol]["path"]),boundary,"2023-01-01")):
            segments.append(dict(provider_symbol=symbol+".US",source_path=path,source_sha256=digest,
                issuer_cik=identity[symbol]["expected_2020_cik"],share_class=share_class,quote_currency="USD",
                quantity_ratio=1,valid_from=start,valid_to=end,notice_known_at=known.isoformat(),
                notice_source=evidence["url"],effective_open=calendar.session_open(boundary).isoformat()))
        frame,receipt=compose_ticker_lineage(symbol+".US",segments,needed)
        old=csv(primary[symbol]["path"])
        np.testing.assert_array_equal(frame.loc[old.index].to_numpy(),old.to_numpy())
        file=out/(symbol+".csv");frame.to_csv(file,index_label="date")
        receipt.update(symbol=symbol,path=str(file),sha256=sha(file),mode="conditional_prefix_then_unchanged_primary",
            additional_sessions=len(frame.index.difference(old.index)),all_original_rows_preserved=True,
            known_at=known.isoformat(),availability_model=model,
            provider_canonical_label_is_not_contemporaneous_exchange_ticker=symbol=="LUMN",
            missing_2019_observations_not_fabricated=True)
        receipts.append(receipt)
    assert sum(r["additional_sessions"] for r in receipts)==2640
    replacements={r["symbol"]:dict(symbol=r["symbol"]+".US",type="csv",path=r["path"],columns={}) for r in receipts}
    combined=[replacements.get(r["symbol"].removesuffix(".US"),r) for r in sources]
    assert len(combined)==505 and {r["symbol"] for r in combined}=={r["symbol"] for r in sources}
    for r in combined:
        if r["symbol"].removesuffix(".US") not in replacements:
            assert r==primary[r["symbol"].removesuffix(".US")]
    bridge=out/"bridge.yaml";bridge.write_text(yaml.safe_dump(dict(sources=combined),sort_keys=False))
    frames=DataLoader(config_path=bridge).fetch([r["symbol"] for r in combined],"2019-01-01","2022-12-31",interval="1D")
    assert len(frames)==505
    total=0;exceptions=[]
    decisions=pd.DatetimeIndex([d for d in calendar.sessions_in_range("2020-12-31","2022-11-30") if calendar.next_session(d).month!=d.month])
    availability={}
    for entry in combined:
        symbol=entry["symbol"];frame=frames[symbol];original=csv(entry["path"])
        assert frame.index.equals(original.index)
        np.testing.assert_allclose(frame,original,rtol=0,atol=1e-12)
        total+=len(frame)
        holes=all_days.difference(frame.index)
        if len(holes):
            exceptions.append(dict(symbol=symbol,first=str(frame.index[0].date()),last=str(frame.index[-1].date()),
                prefix=holes[holes<frame.index[0]].strftime("%Y-%m-%d").tolist(),tail=holes[holes>frame.index[-1]].strftime("%Y-%m-%d").tolist(),
                interior=holes[(holes>=frame.index[0])&(holes<=frame.index[-1])].strftime("%Y-%m-%d").tolist()))
        availability[symbol]=frame.close.reindex(all_days).gt(0).rolling(253,min_periods=253).sum().eq(253).reindex(decisions)
    panel=pd.DataFrame(availability,index=decisions)
    panel.astype(int).to_csv(out/"price_window_observations.csv",index_label="date")
    assert total==previous["candidate_rows"]+2640==499095
    assert int(panel.iloc[0].sum())==497
    save(out/"receipts.json",receipts)
    save(HERE/"native_input_review.json",dict(original_members=505,native_local_loader_frames=505,
        previous_candidate_rows=previous["candidate_rows"],candidate_rows=total,additional_observed_dates=2640,
        repaired_members=7,unchanged_member_sources=498,complete_structural_windows=sum(f.index.equals(all_days) for f in frames.values()),
        remaining_quote_exception_symbols=len(exceptions),remaining_quote_exceptions=exceptions,
        first_decision="2020-12-31",first_required_session="2020-01-02",consecutive_price_observations=253,
        covered_initial_member_windows=int(panel.iloc[0].sum()),initial_windows_still_unavailable=panel.columns[~panel.iloc[0]].tolist(),
        covered_member_decision_cells=int(panel.to_numpy().sum()),total_member_decision_cells=int(panel.size),
        bridge_path=str(bridge),bridge_sha256=sha(bridge),native_source_receipts=str(out/"receipts.json"),
        observations_are_not_total_return_inputs_or_tradability=True,full_strategy_admission=False,
        factor_analysis_calls=0,native_alpha_accounts=0,production_eligible=False))
    print("NATIVE_INPUT_REVIEW 505 frames",total,"rows; initial price windows",int(panel.iloc[0].sum()),"of505",flush=True)


if __name__=="__main__":main()
