"""Freeze a common-pool comparison of two operating-cash-flow valuation signals."""
from pathlib import Path
import subprocess

from common import HERE, read, save, sha

PRIOR=HERE.parent/"equity_downside_semivariance_native_20261111_v1"
OLD=HERE.parent/"equity_relative_volume_native_20261111_v1"
SHARES=HERE.parent/"reported_shares_inputs_20261105_v1"
FINANCIAL=HERE.parent/"broad_universe_source_audit_20261105_v1/financial_coverage"
POLICIES=["baseline","ocfy_blend","fcfy_blend"]
FACTORS={"ocfy":"core_equity_operating_cash_yield","fcfy":"core_equity_free_cash_yield"}


def main():
    assert not (HERE/"protocol.json").exists()
    prior=read(PRIOR/"protocol.json")
    prior_seal=read(PRIOR/"completion.json")
    upstream=read(SHARES/"input_completion.json")
    features=SHARES/"features.json"
    assert upstream["status"]=="SEALED_REPORTED_SHARE_AND_VALUATION_PROXY_INPUTS_WITH_TRADEABILITY_CAVEAT"
    assert prior_seal["stage_complete"] and sha(features)==upstream["files"][str(features)]
    inputs={"prior_protocol":PRIOR/"protocol.json", "prior_results":PRIOR/"results.json",
            "prior_prepared":PRIOR/"runtime/inputs_US_recent_v3/prepared.json",
            "share_features":features,"share_seal":SHARES/"input_completion.json",
            "source_code_receipts":SHARES/"references/receipts.json"}
    for path in inputs.values():
        if path.is_relative_to(PRIOR) and str(path.relative_to(PRIOR)) in prior_seal["sha256"]:
            assert sha(path)==prior_seal["sha256"][str(path.relative_to(PRIOR))]
    protocol=dict(head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),local_version="0.1.18",
        upstream_reference=prior["upstream_reference"],
        references=["https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_port_form_cfp.html",
                    "https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-dividend-and-free-cash-flow-yield-index.pdf"],
        inputs={key:dict(path=str(path),sha256=sha(path)) for key,path in inputs.items()},
        factors=FACTORS, cohorts={"US_recent":dict(prior["cohorts"]["US_recent"],policies=POLICIES)},
        policies={"baseline":"Original US multifactor rank restricted to the common OCFY/FCFY pool.",
                  "ocfy_blend":"75% same-pool original rank plus 25% operating cash flow yield rank.",
                  "fcfy_blend":"75% same-pool original rank plus 25% operating cash flow less PP&E cash capex yield rank."},
        admission={"exclude_sectors":["Financials","Real Estate"],"max_annual_period_age_days":550,
                   "require_same_accession_and_annual_period":True, "quote_relative_tolerance":1e-8,
                   "reported_shares_max_age_days":183,"filing_delay_hours":1,"missing_is_unknown":True,
                   "market_value":"split-rolled reported shares times admitted as-traded formation close",
                   "cashflow_definition":"Annual USD CFO minus actual reported USD PP&E cash capex; negative yield retained."},
        replacement_limit=1,native_account_horizons=["monthly"],costs=["standard","stress"],
        claim_scenarios=["gross","zero"],policy_overrides={},
        predictive={"primary_label":"next_month_end","check_raw_and_blend_all_and_replay":True,
                    "ic_mean":.03,"ir":.5,"positive_ratio":.55,"min_observations":8},
        uncertainty={"main_months":6,"sensitivity_months":[3,12],"draws":100000,"seed":20261114,"family_size":4},
        limitations=["Previously observed price data and historical stock membership.",
                     "Known public report times are modeled as SEC acceptance plus one hour. Current API vintage remains.",
                     "Reported-share proxy excludes unobserved issuance and buybacks after the latest eligible share fact."],
        independent_oos=False,production_eligible=False,no_rescue=True)
    save(HERE/"protocol.json",protocol)
    save(HERE/"freeze_receipt.json",dict(protocol_sha256=sha(HERE/"protocol.json"),frozen_before_new_scores_and_returns=True))
    print("FROZEN_US",sha(HERE/"protocol.json"))


if __name__=="__main__":
    main()
