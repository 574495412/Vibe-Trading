"""Evaluate actual native benches, same-account economics and paired uncertainty."""
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap
from common import HERE, read, save, sha
from verify import compare


def monthly(row, count):
    run = Path(row["run_dir"])
    nav = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True,
                      float_precision="round_trip").equity
    ends = nav.resample("ME").last()
    assert len(ends) == count and ends.gt(0).all()
    gains = ends.pct_change(fill_method=None)
    gains.iloc[0] = ends.iloc[0] / read(run / "config.json")["initial_cash"] - 1
    years = (nav.index[-1] - nav.index[0]).days / 365.25
    assert abs(np.prod(1 + gains)**(1 / years) - 1 - row["calendar_cagr"]) < 1e-10
    return gains, years


def factor_evidence(cohort, protocol):
    folder = HERE / "runtime" / f"inputs_{cohort}_v1"
    settings = protocol["predictive"]
    output = []
    for row in read(folder / "factor_receipts.json"):
        result = row["result"]
        target = Path(result["output_dir"])
        assert result["status"] == "ok" and sha(target / "group_equity.csv") == row["group_sha256"]
        ic = pd.read_csv(target / "ic_series.csv").IC
        assert len(ic) == result["ic_count"] and abs(ic.mean() - result["ic_mean"]) < 5.1e-7
        passed = (result["ic_mean"] > settings["ic_mean"] and result["ir"] > settings["ir"]
                  and result["ic_positive_ratio"] > settings["positive_ratio"]
                  and len(ic) >= settings["min_observations"])
        output.append(dict(row, threshold_pass=bool(passed), ic_sha256=sha(target / "ic_series.csv")))
    assert len(output) == 30
    return output


def main():
    protocol = read(HERE / "protocol.json")
    accounts = []
    factors, comparisons, uncertainty, verdicts, parity = {}, [], [], {}, []
    old = read(HERE.parent / "equity_downside_semivariance_native_20261111_v1/results.json")
    old_controls = {(r["cohort"], r["cost"], r["claim"]): r for r in old["accounts"] if r["policy"] == "baseline"}
    settings = protocol["uncertainty"]
    for cohort, rules in protocol["cohorts"].items():
        verified = read(HERE / "runtime" / f"accounts_{cohort}_v1/verified.json")
        assert not verified["failures"]
        assert verified["actual_benches"] == 12
        rows = verified["accounts"]
        accounts.extend(rows)
        cases = {(r["policy"], r["cost"], r["claim"]): r for r in rows}
        assert len(cases) == 12
        factors[cohort] = factor_evidence(cohort, protocol)
        monthly_paths = {}
        verdicts[cohort] = {}
        for cost in protocol["costs"]:
            for claim in protocol["claim_scenarios"]:
                control = cases["baseline", cost, claim]
                old_control = old_controls[cohort, cost, claim]
                check = compare(old_control, control)
                assert not check["different"], (cohort, cost, claim, check)
                parity.append(dict(cohort=cohort, cost=cost, claim=claim, **check))
                baseline, years = monthly(control, rules["decisions"])
                monthly_paths[f"baseline_{cost}_{claim}"] = baseline
                for policy in ("total_skew_blend", "residual_skew_blend"):
                    candidate = cases[policy, cost, claim]
                    configurations = [read(Path(r["run_dir"]) / "config.json") for r in (control, candidate)]
                    assert ({k: v for k, v in configurations[0].items() if k != "artifact_id"} ==
                            {k: v for k, v in configurations[1].items() if k != "artifact_id"})
                    cagr = candidate["calendar_cagr"] - control["calendar_cagr"]
                    drawdown = candidate["max_drawdown"] - control["max_drawdown"]
                    comparisons.append(dict(cohort=cohort, policy=policy, cost=cost, claim=claim,
                        delta_cagr=cagr, delta_max_drawdown=drawdown, economic_pass=cagr > 0 and drawdown >= 0))
                    gains, other_years = monthly(candidate, rules["decisions"])
                    assert years == other_years and gains.index.equals(baseline.index)
                    monthly_paths[f"{policy}_{cost}_{claim}"] = gains
                    if claim == settings["primary_claim"]:
                        result = paired_block_bootstrap(gains, baseline, block_length=settings["block_length"],
                            n_bootstrap=settings["draws"], annualization=len(gains) / years, confidence=.95,
                            seed=settings["seed"], family_sizes=(1, settings["family_size"]))
                        assert abs(result["cagr_spread"] - cagr) < 1e-10
                        uncertainty.append(dict(cohort=cohort, policy=policy, cost=cost, claim=claim, result=result))
        for policy, raw in (("total_skew_blend", "raw_total_skew"),
                            ("residual_skew_blend", "raw_residual_skew")):
            required = [r["threshold_pass"] for r in factors[cohort] if r["horizon"] == protocol["predictive"]["primary"]
                        and r["factor"] in (policy, raw) and r["split"] in ("all", "replay")]
            economics = [r["economic_pass"] for r in comparisons if r["cohort"] == cohort and r["policy"] == policy]
            intervals = [r["result"]["intervals"][-1]["positive_lower_bound"] for r in uncertainty
                         if r["cohort"] == cohort and r["policy"] == policy]
            assert len(required) == len(economics) == 4 and len(intervals) == 2
            gates = dict(prediction=all(required), economic=all(economics), uncertainty=all(intervals))
            verdicts[cohort][policy] = dict(gates, passed=all(gates.values()))
        pd.DataFrame(monthly_paths).to_csv(HERE / f"{cohort}_monthly_native_returns.csv")
    save(HERE / "results.json", dict(actual_benches=len(accounts), accounts=accounts,
        factor_evidence=factors, economic_comparisons=comparisons, uncertainty=uncertainty,
        gates=verdicts, full_financial_parity=parity, independent_oos=False,
        production_eligible=False, broader_goal_complete=False))
    print("EVALUATED_SKEWNESS", len(accounts), verdicts, flush=True)


if __name__ == "__main__":
    main()
