"""Bind factor definitions and account contrasts before viewing new results."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess

from common import HERE, read, save, sha

REFERENCE = "https://www.nuffield.ox.ac.uk/economics/papers/2008/w2/downside.pdf"
HIGHFREQUENCY = "https://github.com/jonathancornelissen/highfrequency/blob/eb0e84898ce1c44142726412529bbcf9e296a066/R/realizedMeasures.R"
OLD = HERE.parent / "equity_relative_volume_native_20261111_v1"
POLICIES = ["baseline", "total_rms_blend", "downside_blend"]


def main():
    assert not (HERE / "protocol.json").exists()
    prior = read(OLD / "protocol.json")
    old_seal = read(OLD / "completion.json")
    assert old_seal["stage_complete"] and old_seal["actual_benches"] == 24
    inputs = {}
    for key in ("US_early", "US_recent", "HK", "us_total_return", "source_hk_metadata",
                "source_hk_cash_reinvestment", "source_hk_segments", "source_hk_closures"):
        path = Path(prior["inputs"][key]["path"])
        assert sha(path) == prior["inputs"][key]["sha256"]
        inputs[key] = path
    for name, relative in (("restored_early", "runtime/inputs_US_early_wst_v1/prepared.json"),
                           ("restored_cash_sources", "corporate_action_sources.json"),
                           ("prior_results", "results.json"), ("prior_completion", "completion.json")):
        inputs[name] = OLD / relative
        if relative in old_seal["sha256"]:
            assert sha(inputs[name]) == old_seal["sha256"][relative]
    protocol = dict(
        frozen_utc=datetime.now(timezone.utc).isoformat(), version="0.1.18",
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        upstream_reference=dict(version="v0.1.19", commit="cb99dca528695ffe78429483a90399a89f61d614"),
        references=[REFERENCE, HIGHFREQUENCY],
        inputs={key: dict(path=str(path), sha256=sha(path)) for key, path in inputs.items()},
        cohorts={key: dict(rules, policies=POLICIES) for key, rules in prior["cohorts"].items()},
        policies={
            "baseline": "Original score, ranked in common eligible pool.",
            "total_rms_blend": "75% common-pool original rank + 25% negative zero-centered 63-session root mean square rank.",
            "downside_blend": "75% common-pool original rank + 25% negative zero-centered 63-session downside root mean square rank.",
        },
        costs=["standard", "stress"], claim_scenarios=["gross", "zero"],
        native_account_horizons=["monthly"], replacement_limit=1, policy_overrides={},
        factor=dict(id="core_equity_low_downside_rms_63", control_id="core_equity_low_return_rms_63",
                    window=63, higher_score_means="lower measured risk", threshold_return=0.0,
                    normalizer="all 63 complete observed sessions, including zero or positive returns",
                    labels=["5_sessions", "next_month_end", "next_month_downside"],
                    downside_label="Negative forward downside RMS; pure risk forecast, higher means lower future risk.",
                    risk_metric="Daily account maximum drawdown, first-order economic outcome"),
        predictive=dict(primary="next_month_end", risk_label="next_month_downside",
                        ic_mean=.03, ir=.5, positive_ratio=.55, min_observations=8),
        economic=dict(controls=["baseline", "total_rms_blend"], require_higher_cagr=True,
                      require_drawdown_no_worse=True, both_costs_and_cash_marks=True),
        uncertainty=dict(main_months=6, sensitivity_months=[3,12], draws=100000, seed=20261112,
                         primary_claim="zero", local_comparisons=12),
        limitations=[
            "Daily aggregation of realised semivariance. Existing frozen historical universes and return proxies.",
            "Observed replay shares historical source and prior research use.",
            "Use next-session execution and prior frozen account rules. Price events are masked consistently across arms.",
        ], independent_oos=False, production_eligible=False, no_rescue=True,
    )
    save(HERE / "protocol.json", protocol)
    save(HERE / "freeze_receipt.json",
         dict(protocol_sha256=sha(HERE / "protocol.json"), frozen_before_new_rank_analysis_or_returns=True))
    print("FROZEN", sha(HERE / "protocol.json"))


if __name__ == "__main__":
    main()
