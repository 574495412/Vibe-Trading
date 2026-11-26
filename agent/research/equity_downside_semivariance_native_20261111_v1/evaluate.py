"""Read native benchmarks and compare the frozen downside-risk hypothesis."""
from argparse import ArgumentParser
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap

from common import HERE, read, save, sha
from freeze import OLD, POLICIES
from verify import compare

spec = importlib.util.spec_from_file_location("shared_cash_evaluation", OLD / "evaluate.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)


def factor_checks(protocol):
    result = {}
    limits = protocol["predictive"]
    for cohort in protocol["cohorts"]:
        folder = HERE / "runtime" / f"inputs_{cohort}_v3"
        receipts = []
        vectors = {}
        for row in read(folder / "factor_receipts.json"):
            summary = row["result"]
            directory = Path(summary["output_dir"])
            ic = pd.read_csv(directory / "ic_series.csv", parse_dates=["date"], index_col="date").IC
            group = pd.read_csv(directory / "group_equity.csv", index_col=0)
            assert sha(directory / "group_equity.csv") == row["group_sha256"]
            assert len(ic) == summary["ic_count"] and abs(ic.mean() - summary["ic_mean"]) < 5.1e-7
            assert np.allclose(group.iloc[-1], list(row["group_final"].values()), rtol=0, atol=1e-12)
            passes = (summary["ic_mean"] > limits["ic_mean"] and summary["ir"] > limits["ir"]
                      and summary["ic_positive_ratio"] > limits["positive_ratio"]
                      and len(ic) >= limits["min_observations"])
            receipts.append(dict(row, threshold_pass=passes, ic_sha256=sha(directory / "ic_series.csv")))
            vectors[row["horizon"], row["split"], row["factor"]] = ic
        assert len(receipts) == 45
        flags = {}
        correlations = {}
        for label, horizon, factor in (("risk", limits["risk_label"], "raw_downside"),
                                        ("return", limits["primary"], "downside_blend")):
            items = [r["threshold_pass"] for r in receipts if r["horizon"] == horizon
                     and r["factor"] == factor and r["split"] in ("all", "replay")]
            assert len(items) == 2
            flags[label] = all(items)
            a, b = (vectors[horizon, "all", signal] for signal in ("raw_downside", "raw_total_rms"))
            correlations[label] = float(a.corr(b))
        result[cohort] = dict(receipts=receipts, input_review=read(folder / "input_review.json"),
                              gates=flags, pearson_ic_series_correlation=correlations)
    return result


def verify_cash_amendments(control, candidate):
    paths = [Path(row["run_dir"]) for row in (control, candidate)]
    action_lists = [read(path / "config.json").get("us_corporate_actions", []) for path in paths]
    old_positions = {}
    changes = []
    for left, right in zip(*action_lists, strict=True):
        if left == right:
            continue
        pair = (left, right)
        old_index = next(i for i, event in enumerate(pair) if event["kind"] == "unsupported")
        original, verified = pair[old_index], pair[1-old_index]
        symbol, date = original["symbol"], original["date"]
        assert (symbol, date) == (verified["symbol"], verified["date"])
        assert original["terminal"] is False and verified["kind"] in ("split", "dividend")
        if old_index not in old_positions:
            old_positions[old_index] = pd.read_csv(paths[old_index] / "artifacts/positions.csv",
                                                   index_col=0, parse_dates=True)
        daily = old_positions[old_index][symbol]
        before = daily.loc[daily.index < pd.Timestamp(date)]
        assert len(before) and before.iloc[-1] == 0, (symbol, date, before.iloc[-1])
        changes.append(dict(symbol=symbol, date=date, kind=verified["kind"], previous_value=0.0,
                            unrevised_account=(control, candidate)[old_index]["key"]))
    return changes


def evaluate_accounts(protocol, cases, factor_results):
    checks, uncertainty, verdicts = [], [], {}
    settings = protocol["uncertainty"]
    family = settings["local_comparisons"]
    for cohort, cohort_rules in protocol["cohorts"].items():
        expected = {(cohort, policy, cost, claim) for policy in POLICIES for cost in protocol["costs"]
                    for claim in protocol["claim_scenarios"]}
        monthly = {}
        claim_parity = {}
        for cost in protocol["costs"]:
            parity = {}
            for policy in POLICIES:
                gross, zero = (cases.get((cohort, policy, cost, claim)) for claim in ("gross", "zero"))
                parity[policy] = (not compare(gross, zero, ("equity.csv",))["different"]
                                  if gross and zero else None)
                claim_parity[f"{policy}/{cost}"] = parity[policy]
            for claim in protocol["claim_scenarios"]:
                candidate = cases.get((cohort, "downside_blend", cost, claim))
                if candidate is None:
                    continue
                for comparator in protocol["economic"]["controls"]:
                    control = cases.get((cohort, comparator, cost, claim))
                    if control is None:
                        continue
                    changes = verify_cash_amendments(control, candidate)
                    a, b = [read(Path(row["run_dir"]) / "independent_selection_audit.json")
                            for row in (control, candidate)]
                    assert len(a) == len(b) == cohort_rules["decisions"]
                    assert [r["execution"] for r in a] == [r["execution"] for r in b]
                    dc = candidate["calendar_cagr"] - control["calendar_cagr"]
                    dd = candidate["max_drawdown"] - control["max_drawdown"]
                    checks.append(dict(cohort=cohort, cost=cost, claim=claim, control=comparator,
                                       delta_cagr=dc, delta_max_drawdown=dd, gate=dc > 0 and dd >= 0,
                                       different_selections=sum(x["selected"] != y["selected"]
                                                                for x, y in zip(a, b, strict=True)),
                                       verified_account_amendments=changes))
                    if claim != settings["primary_claim"] and parity["downside_blend"] and parity[comparator]:
                        continue
                    r, years = shared.monthly_series(candidate, cohort_rules["decisions"])
                    s, years_other = shared.monthly_series(control, cohort_rules["decisions"])
                    assert years == years_other and r.index.equals(s.index)
                    monthly[f"downside_blend_{cost}_{claim}"] = r
                    monthly[f"{comparator}_{cost}_{claim}"] = s
                    for block in (settings["main_months"], *settings["sensitivity_months"]):
                        stats = paired_block_bootstrap(r, s, block_length=block, n_bootstrap=settings["draws"],
                            annualization=len(r)/years, confidence=.95, seed=settings["seed"], family_sizes=(1,family))
                        assert abs(stats["cagr_spread"] - dc) < 1e-10
                        uncertainty.append(dict(cohort=cohort, cost=cost, claim=claim, control=comparator,
                            primary=claim == settings["primary_claim"] and block == settings["main_months"], result=stats))
        if monthly:
            pd.DataFrame(monthly).to_csv(HERE / f"{cohort}_monthly_native_returns.csv")
        economics = [x["gate"] for x in checks if x["cohort"] == cohort]
        intervals = [next(i["positive_lower_bound"] for i in u["result"]["intervals"] if i["family_size"] == family)
                     for u in uncertainty if u["cohort"] == cohort and u["primary"]]
        expected_missing = sorted(expected.difference(cases))
        verdicts[cohort] = dict(missing_accounts=expected_missing, **factor_results[cohort]["gates"],
                               claim_scenario_nav_parity=claim_parity,
                               economic=all(economics) if len(economics) == 8 else None,
                               uncertainty=all(intervals) if len(intervals) == 4 else None)
        verdict = verdicts[cohort]
        verdict["passed"] = all(verdict[key] is True for key in ("risk", "return", "economic", "uncertainty"))
    return checks, uncertainty, verdicts


def main():
    parser = ArgumentParser()
    parser.add_argument("batches", nargs="+")
    args = parser.parse_args()
    protocol = read(HERE / "protocol.json")
    assert sha(HERE / "protocol.json") == read(HERE / "decision_rules.json")["frozen_protocol_sha256"]
    batches = [read(HERE / "runtime" / name / "verified.json") for name in args.batches]
    rows = [row for batch in batches for row in batch["accounts"]]
    failures = [row for batch in batches for row in batch["failures"]]
    cases = {(r["cohort"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    assert len(cases) == len(rows)
    factors = factor_checks(protocol)
    economics, uncertainty, verdicts = evaluate_accounts(protocol, cases, factors)
    result = dict(batches=args.batches, accounts=rows, actual_benches=len(rows),
                  attempts=len(rows) + len(failures), failure_attempts=failures, factor_evidence=factors,
                  economic_comparisons=economics, uncertainty=uncertainty, gates=verdicts,
                  full_financial_parity=[x for b in batches for x in b["full_control_comparisons"]],
                  independent_oos=False, production_eligible=False, broader_goal_complete=False)
    save(HERE / "results.json", result)
    print("EVALUATED", len(rows), "actual benches;", len(failures), "failed attempts")
    print(verdicts)


if __name__ == "__main__":
    main()
