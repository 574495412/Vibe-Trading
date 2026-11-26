"""Primary price corroboration and old-factor event-day compatibility only."""
from pathlib import Path
import re
import math
import pandas as pd

from common import HERE,STUDIES,read,save,sha


def main():
    source=read(HERE/"runtime/ARNC_annual_corroboration/receipt.json")
    assert source["status"]=="captured" and sha(source["path"])==source["sha256"]
    text=Path(source["text_path"]).read_text()
    assert re.search(r"March 31, 2020 closing market price \(\$\s*16\.06\s*\) of ParentCo",text)
    unit=read(HERE/"HWM_prefix_unit_exception.json")
    assert unit["old_ARNC_last_pre_event_close"]==16.06
    plan=read(STUDIES/"broad_price_units_20261105_v1/normalization_plan.json")
    assert plan["adjustment_histories_as_published"]["HWM"]==[]
    legacy=STUDIES/"high52_momentum_native_20261106_v1/inputs/US/total_return.csv"
    columns=pd.read_csv(legacy,nrows=0).columns
    cases=read(HERE/"runtime/event_inputs_v2/cases.json")
    series=pd.read_csv(legacy,usecols=[columns[0]]+[s+".US" for s in cases],index_col=0,parse_dates=True)
    rows=[]
    for symbol,c in cases.items():
        event=c["event"]
        growth=float(series.at[pd.Timestamp(event["date"]),symbol+".US"]/series.at[pd.Timestamp(event["previous_session"]),symbol+".US"]-1)
        compared=c["conditional_result"]["gross_security_return"]
        assert abs(growth-compared)<1e-7
        rows.append(dict(symbol=symbol,date=event["date"],legacy_feature_growth=growth,
            native_publisher_zero_candidate_growth=compared,absolute_difference=abs(growth-compared),
            same_event_only_not_whole_history_validation=True))
    save(HERE/"primary_price_and_legacy_feature_review.json",dict(primary_ARNC_annual_source=source,
        quoted_parent_2020_03_31_close=16.06,original_Sina_value_matches=True,
        one_price_corroboration_not_whole_history_exchange_certification=True,
        employee_award_adjustment_ratios_not_used=True,
        legacy_feature_file=str(legacy),legacy_feature_sha256=sha(legacy),event_checks=rows,
        all_five_legacy_boundaries_match_conditional_stock_entitlement_model=True,
        HWM_nominal_prefix_exception_does_not_by_itself_imply_bad_legacy_total_return_growth=True,
        legacy_account_metrics_not_changed_or_revalidated=True,factor_analysis_calls=0,
        actual_new_benches=0,production_eligible=False))
    print("CORROBORATED HWM prior close16.06 in original annual filing; 5 old feature event boundaries match")


if __name__=="__main__":main()
