"""Freeze point-in-time HK cash-flow sourcing before expanding coverage."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess

from common import HERE, ROOT, read, save, sha

EXPANDED = HERE.parent/"hk_expansion_rd_20261107_v2"
HKEX = HERE.parent/"hkex_filing_data_20261111_v1"
PRIOR = HERE.parent/"us_cashflow_yield_native_20261111_v1"
INTAKE = ["0001.HK","0700.HK","0002.HK","0003.HK","1038.HK","0006.HK",
          "1928.HK","0066.HK","0027.HK","2313.HK"]


def main():
    assert not (HERE/"protocol.json").exists()
    universe = read(EXPANDED/"universe.json")
    assert universe["as_of"]=="2019-12-31" and len(universe["members"])==50
    candidates = {x["symbol"]:x for x in universe["members"] if x["sector"] not in ("Finance","Properties")}
    assert all(x in candidates for x in INTAKE)
    native = ROOT/"agent/backtest/loaders/hkex_filings.py"
    owner = PRIOR.parent/"equity_downside_semivariance_native_20261111_v1/workflow_owners.json"
    seal = read(PRIOR/"completion.json")
    assert seal["us_stage_complete"] and sha(PRIOR/"hk_cashflow_source_pilot.json")==seal["sha256"]["hk_cashflow_source_pilot.json"]
    files=(EXPANDED/"universe.json",EXPANDED/"prepared.json",HKEX/"completion.json",
           PRIOR/"hk_cashflow_source_pilot.json",PRIOR/"completion.json",native,owner)
    save(HERE/"protocol.json",dict(
        frozen_at=datetime.now(timezone.utc).isoformat(),
        git_head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        local_version="0.1.18",upstream_reference=read(owner)["upstream_commit"],
        universe_anchor=universe["as_of"],historical_members=len(universe["members"]),
        candidate_sectors=["Utilities","Commerce & Industry"],eligible_sectors_population=list(candidates.values()),
        intake_symbols=INTAKE, fiscal_years=list(range(2019,2026)),search_window=["2020-01-01","2026-09-30"],
        year_end_decision_age_limit_days=550, filing_delay_hours=1,
        form_rule="English original annual report with exact fiscal year and issuer attribution; keep all rejected/missing documents.",
        cfo_rule="Consolidated net operating cash from original annual cash-flow statement, positive or negative.",
        shares_rule="Issued ordinary shares at fiscal year end, exact count, single admissible economic share basis.",
        capex_rule="Strict PP&E fixed-asset cash payment. Retain separately any broader capex cash line. Do not treat additions or leased assets as cash spending.",
        currency_rule="Use statement currency and an archived HKD cross available at the actual decision close.",
        post_report_actions="Prices use nominal as-traded units; any unresolved share unit change invalidates the yield.",
        primary_code_source=dict(commit="cfd2b6d099e0029a7b2d311c3719786e75baf8eb",
                                 url="https://github.com/ceta-research/backtests"),
        source_blog="https://blog.cetaresearch.com/fcf-yield-screen-backtest-hong-kong-stocks/",
        native_input_owner=str(native), source_hashes={str(f):sha(f) for f in files},
        factor_goal="Produce admitted inputs before Registry/factor_analysis. Full economic qualification requires a native matched account.",
        independent_oos=False, production_eligible=False))
    print("FROZEN",sha(HERE/"protocol.json"),len(candidates),len(INTAKE),flush=True)


if __name__=="__main__":
    main()
