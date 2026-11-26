"""Freeze source-faithful skewness direction and matched native account cases."""
from datetime import datetime, timezone
from pathlib import Path
import csv
import subprocess

from common import HERE, read, save, sha

OLD = HERE.parent / "equity_relative_volume_native_20261111_v1"
DONOR = HERE.parent / "equity_downside_semivariance_native_20261111_v1"


def main():
    assert not (HERE / "protocol.json").exists()
    prior = read(DONOR / "protocol.json")
    original = read(HERE.parent / "equity_residual_volatility_native_20261111_v1/protocol.json")
    inputs = {key: dict(prior["inputs"][key]) for key in (
        "us_total_return", "source_hk_metadata", "source_hk_cash_reinvestment",
        "source_hk_segments", "source_hk_closures")}
    for cohort in ("US_recent", "HK"):
        path = DONOR / "runtime" / f"inputs_{cohort}_v3/prepared.json"
        inputs[cohort] = dict(path=str(path), sha256=sha(path))
    inputs["us_ff_daily_receipt"] = original["inputs"]["us_ff_daily_receipt"]
    for row in inputs.values():
        assert sha(row["path"]) == row["sha256"]
    sources = HERE / "runtime/sources"
    receipt = read(sources / "receipt.json")
    for name, row in receipt["files"].items():
        assert sha(sources / name) == row["sha256"]
    definitions = {r["Acronym"]: r for r in receipt["definitions"]}
    assert float(definitions["ReturnSkew3F"]["Sign"]) == float(definitions["ReturnSkew"]["Sign"]) == -1
    policies = ["baseline", "total_skew_blend", "residual_skew_blend"]
    protocol = dict(frozen_at=datetime.now(timezone.utc).isoformat(), version=prior["version"],
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        upstream_reference=prior["upstream_reference"], inputs=inputs,
        references=[receipt["files"]["skew_source.py.txt"]["url"], receipt["files"]["SignalDoc.csv"]["url"]],
        source_commit="9f053398c4995651d822e90d81526d0644c6f3e5", source_receipt_sha256=sha(sources / "receipt.json"),
        cohorts={key: dict(prior["cohorts"][key], policies=policies) for key in ("US_recent", "HK")},
        policies=dict(baseline="Original ranks re-ranked on identical complete skewness-eligible observations.",
            total_skew_blend="75% baseline rank + 25% negative previous-month total-skewness rank.",
            residual_skew_blend="75% baseline rank + 25% negative previous-month residual-skewness rank."),
        costs=["standard", "stress"], claim_scenarios=["gross", "zero"], native_account_horizons=["monthly"],
        replacement_limit=1, policy_overrides={},
        factor=dict(id="core_equity_neg_resid_skew_monthly", control_id="core_equity_neg_total_skew_monthly",
            primary_label="next_month_end", secondary_label="5_sessions", direction=-1,
            measurement="Previous complete month, population central third moment / second moment^1.5, minimum 15 complete sessions.",
            US="Intercept+FF3 on daily stock excess return; known-source extra-month lag.",
            HK="Intercept+2800.HK on HKD action-aware returns; local single-market adaptation."),
        predictive=dict(primary="next_month_end", ic_mean=.03, ir=.5, positive_ratio=.55, min_observations=8),
        economic=dict(require_higher_cagr=True, drawdown_no_worse=True, both_costs_and_claims=True),
        uncertainty=dict(primary_claim="zero", block_length=6, draws=100000, seed=20261116, family_size=8),
        no_rescue=True, independent_oos=False, production_eligible=False,
        limitations=["Previously researched fixed historical equity cohorts and current return/FF vintages.",
            "Full-session requirement, extra month availability lag and HK CAPM proxy differ from CRSP source.",
            "US total return minus daily RF differs from source raw-return total skewness.",
            "Prior native lot, dividend, custody, settlement and corporate action model contracts remain conditional."],
        dedup_prior_discoveries=dict(FIP="Already rejected in paper_factor_rd_20261106_v1; not retested.",
            seasonality="Existing same-calendar-month Registry factor; not presented as new."))
    save(HERE / "protocol.json", protocol)
    save(HERE / "freeze_receipt.json", dict(protocol_sha256=sha(HERE / "protocol.json"),
        frozen_before_new_factor_panels_and_accounts=True))
    print("FROZEN_SKEWNESS", sha(HERE / "protocol.json"), flush=True)


if __name__ == "__main__":
    main()
