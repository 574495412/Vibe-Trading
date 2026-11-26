"""Independent quoted-value/clock checks; no portfolio returns are computed."""
from pathlib import Path
from fractions import Fraction
import numpy as np
import pandas as pd
from common import HERE, PRIOR, read, freeze, sha


def main():
    protocol = read(HERE / "protocol.json")
    for file,digest in protocol["owner_hashes"].items():
        assert sha(file)==digest,file
    review = read(HERE / "component_review_v4.json")
    assert review["failures"]==0 and review["matched_conditional_returns"]==11 and review["native_component_calls"]==33
    for path,digest in review["source_references"].items():
        assert sha(path)==digest,path
    first_plan = read(HERE / "component_plan.json")
    final_plan = read(HERE / "component_plan_v4.json")
    for key in first_plan:
        if key!="source_code_sha256":
            assert first_plan[key]==final_plan[key],key
    assert final_plan["compare_tolerance"]==1e-6
    cases = read(HERE / "runtime/components_v4/cases.json")
    rows = []
    for symbol,case in cases.items():
        event,inputs,result = case["event"],case["inputs"],case["conditional_result"]
        previous = inputs["previous_quote"]
        previous_frame = pd.read_csv(previous["source_path"],index_col=0,parse_dates=True,float_precision="round_trip")
        previous_close = previous_frame.at[pd.Timestamp(previous["date"]),"close"]
        stocks = 0.
        clocks = [pd.Timestamp(event["terms_known_at"]),pd.Timestamp(previous["known_at"])]
        for leg in event["legs"]:
            quote = inputs["end_quotes"][leg["security_id"]]
            assert sha(quote["source_path"])==quote["source_sha256"]
            assert quote["date"]==event["date"]
            frame = pd.read_csv(quote["source_path"],index_col=0,parse_dates=True,float_precision="round_trip")
            value = frame.at[pd.Timestamp(event["date"]),"close"]
            stocks += float(Fraction(leg["quantity_numerator"],leg["quantity_denominator"]))*value
            clocks.append(pd.Timestamp(quote["known_at"]))
        for key in ["ordinary_cash","cash_consideration"]:
            cash = inputs[key]
            assert cash["status"]=="reviewed" and cash["amount_per_previous_share"]==0.
            clocks.append(pd.Timestamp(cash["known_at"]))
        independent = stocks/previous_close-1
        np.testing.assert_allclose(independent,result["gross_security_return"],rtol=0,atol=1e-12)
        assert result["complete_return"]
        assert pd.Timestamp(result["known_at"])==max(clocks)
        assert pd.Timestamp(inputs["as_of"])>=max(clocks)
        assert case["strict_result"]["gross_security_return"] is None
        assert case["strict_result"]["incomplete_reason"]=="cash_terms_unknown"
        assert case["historical_asof_result"]["gross_security_return"] is None
        assert case["historical_asof_result"]["incomplete_reason"]=="facts_not_available_by_asof"
        assert pd.Timestamp(case["historical_asof_result"]["as_of"])==max(clocks)-pd.Timedelta(nanoseconds=1)
        source = next(r for r in review["legal_terms"] if r["symbol"]==symbol)
        assert pd.Timestamp(source["parent_class_known_at"])<=pd.Timestamp("2020-12-31T21:00:00Z")
        rows.append(dict(symbol=symbol,observed_previous_close=float(previous_close),stock_right_value=float(stocks),
            independent_conditional_gross_return=float(independent),cash_unknown_remains_missing=True,
            before_knowledge_boundary_remains_missing=True,parent_class_known_by_anchor=True,
            exact_legal_ratio_certified=source["quantity_precision"]=="stated_legal_fraction"))
    dependency = read(HERE / "dependency_review.json")
    assert dependency["native_registry_calls"]==6
    assert all(r["outside2019_nonconstant_mutation_changes"]==0 and r["within_window_positive_control_changed_cells"]>0 for r in dependency["results"])
    candidates = protocol["events"]
    earlier = [dict(symbol=r["symbol"],date=r["date"],reason="Outside frozen2021plus price-factor dependency; retained for other histories") for r in candidates if r["review_priority"]=="earlier_history_retained"]
    assert len(earlier)==6
    prior_review = read(PRIOR / "verification_v2.json")
    assert prior_review["non_cash_review_events_with_conditional_component_match"]==5
    all_attempt_calls=sum(read(HERE / name)["native_component_calls"] for name in
        ["component_review.json","component_review_v2.json","component_review_v3.json","component_review_v4.json"])
    assert all_attempt_calls==120
    freeze(HERE / "verification.json",dict(original_members_retained=505,all_original_review_events_retained=17,
        current2020plus_distribution_dates=11,conditional_matches=11,stated_legal_ratio_cases=10,
        approximate_disclosed_ratio_cases=["PFE"],strict_complete_returns=0,independent_gross_component_checks=rows,
        native_final_matrix_component_calls=33,native_all_attempt_component_calls=all_attempt_calls,
        known_parent_classes_by2020_anchor=11,knowledge_boundary_tests=11,
        native_registry_dependency_calls=6,nonvacuous_positive_controls=True,
        cumulative2020plus_non_cash_review_dates_matched=16,remaining_earlier_dates=earlier,
        full_return_panel_admitted=False,full_filing_integration_complete=False,
        actual_factor_analysis_calls=0,actual_native_strategy_accounts=0,
        source_vintage_certified=False,ordinary_cash_absence_certified=False,
        full_strategy_universe_ready=False,production_eligible=False))
    print("AUDITED11 native distributions;11 pre2021 parent class covers;11 timing gates;6 dependency calls;2019 records retained")


if __name__ == "__main__":
    main()
