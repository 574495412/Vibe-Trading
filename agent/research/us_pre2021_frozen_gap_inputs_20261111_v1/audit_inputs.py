"""Independently reconcile prepared input values and observation windows."""
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals

from common import HERE, STUDIES, read, save, sha


def csv(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    report=read(HERE/"native_input_review.json")
    current=yaml.safe_load(Path(report["bridge_path"]).read_text())["sources"]
    before=read(STUDIES/"us_pre2021_terminal_events_20261111_v1/cohort_extension.json")
    original=yaml.safe_load(Path(before["bridge_path"]).read_text())["sources"]
    old={r["symbol"]:r for r in original}
    assert {r["symbol"] for r in current}==set(old) and len(current)==505
    receipts=read(report["native_source_receipts"])
    repaired={r["symbol"]+".US":r for r in receipts}
    added=0;row_count=0;source_checks=[]
    calendar=xcals.get_calendar("XNYS")
    sessions=calendar.sessions_in_range("2019-01-01","2022-12-31")
    panel=pd.read_csv(HERE/"runtime/cohort_candidates_v1/price_window_observations.csv",index_col=0,parse_dates=True)
    window_counts={d:0 for d in panel.index}
    for entry in current:
        symbol=entry["symbol"];frame=csv(entry["path"])
        row_count+=len(frame)
        original_frame=csv(old[symbol]["path"])
        assert frame.index.is_unique and frame.index.is_monotonic_increasing
        assert frame.index.isin(sessions).all()
        if symbol not in repaired:
            assert entry==old[symbol]
        else:
            receipt=repaired[symbol]
            assert sha(receipt["path"])==receipt["sha256"]
            additions=frame.index.difference(original_frame.index)
            assert len(additions)==receipt["additional_sessions"]
            added+=len(additions)
            if symbol=="AEP.US":
                assert sha(receipt["source_path"])==receipt["source_sha256"]
                expected=csv(receipt["source_path"])
                assert expected.index.equals(frame.index)
                np.testing.assert_allclose(frame,expected,rtol=0,atol=1e-12)
            elif symbol=="CBOE.US":
                np.testing.assert_array_equal(frame.loc[original_frame.index],original_frame)
                assert sha(receipt["source_path"])==receipt["source_sha256"]
                np.testing.assert_allclose(frame.loc[additions],csv(receipt["source_path"]).loc[additions],rtol=0,atol=1e-12)
            else:
                np.testing.assert_array_equal(frame.loc[original_frame.index],original_frame)
                for segment in receipt["segments"]:
                    assert sha(segment["source_path"])==segment["source_sha256"]
                    part=csv(segment["source_path"])
                    days=part.index[(part.index>=segment["valid_from"])&(part.index<segment["valid_to"])]
                    assert len(days)==segment["selected_rows"]
                    np.testing.assert_allclose(frame.loc[days],part.loc[days],rtol=0,atol=1e-12)
            source_checks.append(dict(symbol=symbol,actual_additional_sessions=len(additions),all_selected_values_reconciled=True))
        # Independent set-based validation, not the rolling implementation used in preparation.
        dates=set(frame.index)
        for day in panel.index:
            i=sessions.get_loc(day);window=sessions[i-252:i+1]
            covered=len(window)==253 and set(window)<=dates and bool(frame.loc[window.intersection(frame.index),"close"].gt(0).all())
            assert covered==bool(panel.at[day,symbol]),(symbol,day)
            window_counts[day]+=int(covered)
    assert added==2640 and row_count==499095
    assert sum(window_counts.values())==11876
    assert window_counts[panel.index[0]]==497
    identities=read(HERE/"identity_review.json")
    covers={r["symbol"]:r for r in identities["original_cover_reviews"]}
    assert len(covers)==15
    assert all(covers[s]["exact_context_cik_class_linked"] for s in identities["seven_conditional_price_repairs"])
    source_rows={r["symbol"]:r for r in read(HERE/"frozen_source_comparison.json")["rows"] if r.get("path")}
    yahoo={r["symbol"]:r for r in read(HERE/"native_yahoo_replay.json")["rows"] if r.get("path")}
    when_issued=[]
    for row in identities["actual_regular_way_warmup"]:
        symbol=row["symbol"]
        source=yahoo[symbol] if symbol=="VNT" else source_rows[symbol]
        observed=csv(source["path"])
        early=observed.index[observed.index<pd.Timestamp(row["regular_way_first_session"])]
        actual=csv(next(r["path"] for r in current if r["symbol"]==symbol+".US"))
        assert not actual.index.intersection(early).size
        when_issued.append(dict(symbol=symbol,pre_regular_rows_retained_separately=len(early),
            excluded_from_native_primary_bridge=True,first_253_regular_sessions_observed=row["first_253_regular_sessions_observed"]))
    assert sum(r["pre_regular_rows_retained_separately"] for r in when_issued)==33
    plan=read(HERE/"native_quote_plan.json")
    for r in plan["owner_sources_before"].values():assert sha(r["archive"])==r["sha256"]
    # The old intake's recorded Yahoo source versions are still recoverable exactly.
    intake=read(STUDIES/"us_pre2021_universe_inputs_20261111_v1/runtime/prices_v1/plan.json")
    for path,digest in intake["native_owner_sha256"].items():
        if path in plan["owner_sources_before"]:
            assert sha(plan["owner_sources_before"][path]["archive"])==digest
        else:assert sha(path)==digest
    save(HERE/"verification.json",dict(original_members_preserved=505,actual_native_loader_frames=505,
        candidate_rows=row_count,additional_observed_dates=added,individual_repairs=source_checks,
        unchanged_member_sources=498,independent_253_session_checks=12120,covered_source_member_windows=11876,
        covered_initial_windows=497,regular_way_exclusions=when_issued,
        previous_Yahoo_owner_versions_recoverable=True,native_default_frozen_controls=5,
        all_selected_values_reconciled=True,fitted_unit_scaling_factors=0,
        unknown_cash_dividends_or_split_fields_defaulted=False,
        full_strategy_universe_ready=False,factor_analysis_calls=0,actual_alpha_accounts=0,production_eligible=False))
    print("AUDITED_FROZEN_GAP_INPUTS 505 members; 2640 actual additions; 12120 independent window checks; 33 when-issued rows excluded")


if __name__=="__main__":main()
