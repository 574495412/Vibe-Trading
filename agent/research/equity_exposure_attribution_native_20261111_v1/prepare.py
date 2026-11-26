"""Freeze historical HK budget controls from audited prior native accounts."""
from pathlib import Path
import subprocess

import pandas as pd

from common import HERE, read, save, sha

PRIOR = HERE.parent/"equity_correlation_cap_native_20261111_v1"


def main():
    out = HERE/"runtime/inputs_HK_v1"
    out.mkdir(parents=True)
    old = read(PRIOR/"protocol.json")
    seal = read(PRIOR/"completion.json")
    assert seal["stage_complete"] and sha(PRIOR/"results.json")==seal["sha256"]["results.json"]
    results = read(PRIOR/"results.json")
    item_path = PRIOR/"runtime/inputs_HK_v1/prepared.json"
    assert sha(item_path)==seal["sha256"][str(item_path.relative_to(PRIOR))]
    earlier = read(item_path)
    item = earlier["markets"]["HK"]
    rules = dict(old["cohorts"]["HK"],policies=["matched_schedule","scaled_budget"])
    decisions = item["calendars"]["monthly"]["executions"]
    hashes = dict(earlier["source_and_input_hashes"])
    hashes.update({str(p):sha(p) for p in (PRIOR/"results.json",PRIOR/"completion.json",item_path)})
    accounts = {}
    for cost in old["costs"]:
        key = lambda r: r["cohort"]=="HK" and r["cost"]==cost and r["claim"]=="zero"
        baseline = next(r for r in results["reused_controls"] if key(r))
        candidate = next(r for r in results["accounts"] if key(r) and r["policy"]=="correlation_cap")
        accounts[cost] = dict(baseline=baseline,candidate=candidate)
    std = accounts["standard"]
    budget = rules["budget"]*std["candidate"]["average_gross_exposure"]/std["baseline"]["average_gross_exposure"]
    assert 0 < budget < rules["budget"]
    schedules = {}
    for cost, pair in accounts.items():
        run = Path(pair["candidate"]["run_dir"])
        target = run/"artifacts/target_positions.csv"
        audit = run/"independent_selection_audit.json"
        for f in (target,audit):
            assert sha(f)==seal["sha256"][str(f.relative_to(PRIOR))]
            hashes[str(f)] = sha(f)
        a = read(audit)
        assert [r["execution"] for r in a]==decisions
        observations = pd.read_csv(target,index_col=0).loc[decisions]
        for day,row in zip(decisions,a,strict=True):
            slots = row["target_slots"]
            assert (observations.loc[day]>0).sum()==slots
            assert abs(observations.loc[day].sum()-slots*rules["budget"]/rules["top_k"])<1e-12
        schedules[cost] = {"matched_schedule":{r["execution"]:r["target_slots"]*rules["budget"]/rules["top_k"] for r in a},
                           "scaled_budget":dict.fromkeys(decisions,budget)}
    schedule = out/"budget_schedules.json"
    save(schedule,schedules)
    item["budget_schedules"] = {"path":str(schedule),"sha256":sha(schedule)}
    item["scores"] = {policy:item["scores"]["baseline"] for policy in rules["policies"]}
    protocol = dict(head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        local_version="0.1.18",upstream_reference=old["upstream_reference"], references=old["references"],
        cohorts={"HK":rules}, policies={"matched_schedule":"Unconstrained ranks and the historical constrained target budget on each date.",
          "scaled_budget":"Unconstrained ranks and a constant ex-post-scaled target budget."},
        accounts=accounts, costs=old["costs"],claim_scenarios=["zero"],
        native_account_horizons=["monthly"],replacement_limit=1,policy_overrides={},
        limitations=["Historical attribution uses previously observed candidate target slots and exposure.",
                     "Actual exposure still depends on lot sizes, prices, fills, settlement and realized holdings."],
        fixed_budget=budget, scaled_reference_cost="standard", close_enough_exposure_pp=1.0,
        outputs_are_descriptive=True, independent_oos=False, production_eligible=False)
    save(HERE/"protocol.json",protocol)
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    (out/"factor_receipts.json").write_bytes((item_path.parent/"factor_receipts.json").read_bytes())
    for p in (Path(__file__),schedule,HERE/"protocol.json"):
        hashes[str(p)] = sha(p)
    save(out/"prepared.json",dict(cohort="HK",protocol_sha256=sha(HERE/"protocol.json"),
                                   markets={"HK":item},source_and_input_hashes=hashes))
    print("FROZEN_HK",sha(HERE/"protocol.json"),"fixed",budget,flush=True)


if __name__=="__main__":
    main()
