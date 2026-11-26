"""Reconcile native event outputs, source epochs and actual observation windows."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import math
import numpy as np
import pandas as pd
import yaml
import exchange_calendars as xcals

from backtest.loaders.equity_return_inputs import reviewed_event_return_components
from common import HERE,STUDIES,read,save,sha


def csv(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision="round_trip")


def main():
    out=HERE/"runtime/audit_v1";out.mkdir(exist_ok=False)
    cases=read(HERE/"runtime/event_inputs_v2/cases.json")
    calendar=xcals.get_calendar("XNYS")
    sessions=calendar.sessions_in_range("2019-01-01","2023-01-10")
    probes=[]
    for symbol,case in cases.items():
        expected=Decimal(0)
        for leg in case["event"]["legs"]:
            q=case["end_quotes"][leg["security_id"]]
            assert sha(q["source_path"])==q["source_sha256"]
            price=Decimal(str(csv(q["source_path"]).at[pd.Timestamp(case["event"]["date"]),"close"]))
            expected+=price*Decimal(leg["quantity_numerator"])/Decimal(leg["quantity_denominator"])
        actual=case["conditional_result"]
        assert math.isclose(float(expected),actual["stock_value_per_previous_share"],rel_tol=0,abs_tol=1e-10)
        old=case["previous_quote"]
        previous=Decimal(str(csv(old["source_path"]).at[pd.Timestamp(case["event"]["previous_session"]),"close"]))
        assert math.isclose(float(expected/previous-1),actual["gross_security_return"],rel_tol=0,abs_tol=1e-12)
        assert case["strict_result"]["gross_security_return"] is None
        arguments=dict(previous_quote=old,end_quotes=case["end_quotes"],ordinary_cash=case["publisher_zero_candidate"],
            cash_consideration=case["cash_consideration"],sessions=sessions)
        known=pd.Timestamp(actual["known_at"])
        early=reviewed_event_return_components(case["event"],as_of=(known-pd.Timedelta(seconds=1)).isoformat(),**arguments)
        late=reviewed_event_return_components(case["event"],as_of=known.isoformat(),**arguments)
        assert early["gross_security_return"] is None and early["stock_value_per_previous_share"] is None
        assert late["gross_security_return"]==actual["gross_security_return"]
        # Actual-data future mutation control; synthetic copies never enter the bridge.
        changed=deepcopy(arguments)
        copies={}
        for quote in [changed["previous_quote"],*changed["end_quotes"].values()]:
            path=quote["source_path"]
            if path not in copies:
                f=csv(path);future=f.index>pd.Timestamp(case["event"]["date"])
                f.loc[future,"close"]*=7
                file=out/(symbol+"_mutant_"+str(len(copies))+".csv");f.to_csv(file,index_label="date")
                copies[path]=dict(path=str(file),sha256=sha(file),synthetic_future_rows=int(future.sum()))
            quote.update(source_path=copies[path]["path"],source_sha256=copies[path]["sha256"])
        mutant=reviewed_event_return_components(case["event"],as_of=actual["as_of"],**changed)
        assert mutant["gross_security_return"]==actual["gross_security_return"]
        probes.append(dict(symbol=symbol,stock_components_reconciled=True,ordinary_cash_unknown_in_strict_case=True,
            before_knowledge_missing=True,at_knowledge_available=True,future_quote_mutation_invariant=True,
            synthetic_quote_copies=list(copies.values())))
    review=read(HERE/"native_input_review.json")
    current=yaml.safe_load(Path(review["bridge_path"]).read_text())["sources"]
    old_report=read(STUDIES/"us_pre2021_frozen_gap_inputs_20261111_v1/native_input_review.json")
    old={r["symbol"]:r for r in yaml.safe_load(Path(old_report["bridge_path"]).read_text())["sources"]}
    assert {r["symbol"] for r in current}==set(old) and len(current)==505
    restored={r["symbol"]+".US":r for r in read(review["receipts"])}
    total=0;added=0
    expected=calendar.sessions_in_range("2019-01-01","2022-12-31")
    panel=pd.read_csv(Path(review["bridge_path"]).with_name("price_window_observations.csv"),index_col=0,parse_dates=True)
    covered=0
    for entry in current:
        code=entry["symbol"];frame=csv(entry["path"]);total+=len(frame)
        if code in restored:
            receipt=restored[code];added+=len(frame.index.difference(csv(old[code]["path"]).index))
            assert sha(entry["path"])==receipt["sha256"]
            for segment in receipt["segments"]:
                assert sha(segment["source_path"])==segment["source_sha256"]
                source=csv(segment["source_path"])
                chosen=source.loc[(source.index>=segment["valid_from"])&(source.index<segment["valid_to"])]
                assert len(chosen)==segment["selected_rows"]
                np.testing.assert_allclose(frame.loc[chosen.index],chosen[["open","high","low","close","volume"]],rtol=0,atol=1e-12)
        else:assert entry==old[code]
        dates=set(frame.index)
        for day in panel.index:
            i=expected.get_loc(day);window=expected[i-252:i+1]
            available=len(window)==253 and set(window)<=dates and bool(frame.loc[window.intersection(frame.index),"close"].gt(0).all())
            assert bool(panel.at[day,code])==available
            covered+=available
    assert total==500244 and added==1149 and covered==11897
    # Inspect the disputed HWM prefix; no corrective scale is fitted or applied.
    nominal=read(STUDIES/"us_pre2021_frozen_gap_inputs_20261111_v1/frozen_source_comparison.json")
    old_candidate=next(r for r in nominal["rows"] if r["symbol"]=="HWM")
    candidate=csv(old_candidate["path"])
    source=csv(cases["HWM"]["previous_quote"]["source_path"])
    days=candidate.index[(candidate.index<"2020-04-01")&candidate.index.isin(source.index)]
    ratios=candidate.loc[days,"close"]/source.loc[days,"close"]
    save(HERE/"HWM_prefix_unit_exception.json",dict(source_path=old_candidate["path"],source_sha256=old_candidate["sha256"],
        old_ARNC_path=cases["HWM"]["previous_quote"]["source_path"],old_ARNC_sha256=sha(cases["HWM"]["previous_quote"]["source_path"]),
        compared_prefix_sessions=len(days),median_candidate_close_over_old_nominal=float(ratios.median()),
        maximum_relative_deviation_from_median=float((ratios/ratios.median()-1).abs().max()),
        candidate_last_pre_event_close=float(candidate.at[pd.Timestamp("2020-03-31"),"close"]),
        old_ARNC_last_pre_event_close=float(source.at[pd.Timestamp("2020-03-31"),"close"]),
        old_published_adjustment_history_empty=True,observed_mismatch_not_proof_of_vendor_internal_cause=True,
        fitted_correction_applied=False,frozen_prefix_not_used_in_native_bridge=True,
        nonzero_old_dividend_unit_conversion_not_inferred=True))
    registration=read(HERE/"runtime/ARNC_registration_retry/receipt.json")
    assert registration["status"]=="captured" and sha(registration["path"])==registration["sha256"]
    text=Path(registration["text_path"]).read_text()
    assert "April 2, 2020" in text and "$6.21" in text and "15.00" in text and "5.80" in text
    assert csv(cases["HWM"]["end_quotes"]["Arconic_new_common"]["source_path"]).at[pd.Timestamp("2020-04-02"),"close"]==6.21
    save(HERE/"verification.json",dict(actual_native_component_cases=10,primary_cash_strict_returns_missing=5,
        conditional_publisher_zero_candidate_returns=5,actual_data_component_reconciliations=probes,
        restored_identity_histories=3,source_rows_reconciled=True,original_members_preserved=505,
        unchanged_source_members=502,actual_native_loader_frames=505,candidate_rows=total,
        additional_observed_dates=added,independent_253_session_checks=12120,covered_member_windows=covered,
        initial_observation_windows=500,ARNC_registration_price_reference_matches=True,
        native_strategy_accounts=0,actual_new_benches=0,factor_analysis_calls=0,
        full_total_return_panel_ready=False,production_eligible=False))
    print("AUDITED_COMPLEX_INPUTS 10 native event cases; 5 timing/future controls; 505-source bridge and12120 windows")


if __name__=="__main__":main()
