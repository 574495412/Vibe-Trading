"""Freeze the held-position correlation constraint before any candidate outcomes."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess

from common import HERE, read, save, sha

PRIOR = HERE.parent / "equity_downside_semivariance_native_20261111_v1"
REFERENCES = [
    "https://www.tobam.fr/wp-content/uploads/2014/12/TOBAM-JoPM-Maximum-Div-2008.pdf",
    "https://www.quantconnect.com/docs/v2/research-environment/applying-research/uncorrelated-assets",
    "https://github.com/dcajasn/Riskfolio-Lib/blob/344b899eb72e5636330647f08e3c5d88a8f71a84/riskfolio/src/HCPortfolio.py",
]


def main():
    protocol_path = HERE / "protocol.json"
    assert not protocol_path.exists()
    old = read(PRIOR / "protocol.json")
    seal = read(PRIOR / "completion.json")
    assert seal["stage_complete"] and seal["actual_benches"] == 36
    inputs = {}
    for name, relative in {
        "prior_results":"results.json", "prior_seal":"completion.json", "prior_protocol":"protocol.json",
        "price_preparation":"prepare.py", "restored_early_account":"runtime/inputs_US_early_sources_v1/prepared.json",
        "workflow_owners":"workflow_owners.json", "US_early":"runtime/inputs_US_early_v3/prepared.json",
        "US_recent":"runtime/inputs_US_recent_v3/prepared.json", "HK":"runtime/inputs_HK_v3/prepared.json",
    }.items():
        path = PRIOR / relative
        digest = sha(path)
        assert relative not in seal["sha256"] or digest == seal["sha256"][relative]
        inputs[name] = dict(path=str(path), sha256=digest)
    protocol = dict(
        frozen_utc=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(), local_version="0.1.18",
        upstream_reference=old["upstream_reference"], inputs=inputs, references=REFERENCES,
        cohorts={key: dict(rules, policies=["baseline","correlation_cap"]) for key,rules in old["cohorts"].items()},
        policies={
            "baseline":"The exact prior multifactor score and funded-holdings dropout.",
            "correlation_cap":"Use the same scores and base budget. Block highly correlated pairs during deterministic incumbent and entrant selection.",
        },
        correlation=dict(lookback_sessions=63, upper_pearson=.60, include_completed_formation_close=True,
                         blocked_if="Pearson strictly greater than .60, or pair correlation undefined",
                         basis="All 63 complete close-to-close returns on inherited local session grids",
                         selection="Greedily retain compatible incumbent candidates in rank order. Protect all but one of those incumbents, then fill by original rank subject to compatibility. Cash remains for any empty slot.",
                         realized="Target-only constraint. Report actual funded conflicts after native fills separately."),
        replacement_limit=1, native_account_horizons=["monthly"], costs=["standard","stress"],
        claim_scenarios=["gross","zero"], policy_overrides={},
        primary_accounts="12 candidate accounts; 12 prior native same-score controls; fresh cap-disabled parity checks in each market window.",
        economic=dict(need_higher_cagr=True, need_no_deeper_drawdown=True, all_costs_and_claims=True,
                      require_concentration_effect=True),
        uncertainty=dict(main_months=6, sensitivity_months=[3,12], draws=100000, seed=20261113,
                         primary_claim="zero", family_size=6),
        limitations=["Prior observed history and research universes", "Returns data inherit corporate action and vintage limits",
                     "Observed correlations can change and capacity can prevent native targets being realized"],
        no_rescue=True, independent_oos=False, production_eligible=False,
    )
    save(protocol_path, protocol)
    save(HERE/"freeze_receipt.json", dict(protocol_sha256=sha(protocol_path), frozen_before_new_target_and_return_evidence=True))
    print("FROZEN", sha(protocol_path))


if __name__=="__main__":
    main()
