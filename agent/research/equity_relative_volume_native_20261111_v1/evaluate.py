"""Evaluate the frozen factor and verified native accounts."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.validation import paired_block_bootstrap

from common import HERE, read, save, sha
from verify import compare

PREPARED = {"HK": "inputs_HK_v2", "US_early": "inputs_US_early_v2", "US_recent": "inputs_US_recent_v2"}


def factor_checks(protocol, runtime):
    evidence = {}
    gate = protocol["predictive"]
    label = protocol["factor"]["primary_label"]
    for cohort, stage in PREPARED.items():
        folder = runtime / stage
        receipts = read(folder / "factor_receipts.json")
        checks = []
        for row in receipts:
            result = row["result"]
            assert result["status"] == "ok"
            directory = Path(result["output_dir"])
            ic = pd.read_csv(directory / "ic_series.csv")["IC"]
            group = pd.read_csv(directory / "group_equity.csv", index_col=0)
            assert sha(directory / "group_equity.csv") == row["group_sha256"]
            assert read(directory / "ic_summary.json")["ic_count"] == len(ic) == result["ic_count"]
            assert len(ic) and abs(ic.mean() - result["ic_mean"]) < 5.1e-7
            assert np.allclose(group.iloc[-1], list(row["group_final"].values()), rtol=0, atol=1e-12)
            required = row["horizon"] == label and row["split"] in ("all", "replay") and row["factor"] in gate["components"]
            passed = (result["ic_mean"] > gate["ic_mean"] and result["ir"] > gate["ir"]
                      and result["ic_positive_ratio"] > gate["positive_ratio"]
                      and len(ic) >= gate["min_observations"])
            checks.append(dict(row, required=required, passed=passed, ic_sha256=sha(directory / "ic_series.csv")))
        assert len(checks) == 18 and sum(r["required"] for r in checks) == 4
        evidence[cohort] = dict(coverage=read(folder / "input_review.json"), receipts=checks,
                                passed=all(r["passed"] for r in checks if r["required"]))
    return evidence


def monthly_series(row, count):
    path = Path(row["run_dir"])
    equity = pd.read_csv(path / "artifacts/equity.csv", index_col=0, parse_dates=True,
                         float_precision="round_trip").equity
    months = equity.resample("ME").last()
    assert len(months) == count and months.notna().all() and months.gt(0).all()
    returns = months.pct_change(fill_method=None)
    returns.iloc[0] = months.iloc[0] / read(path / "config.json")["initial_cash"] - 1
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    assert abs(np.prod(1 + returns)**(1 / years) - 1 - row["calendar_cagr"]) < 1e-10
    return returns, years


def input_parity(baseline, candidate):
    paths = [Path(row["run_dir"]) for row in (baseline, candidate)]
    left, right = (read(path / "config.json") for path in paths)
    key = "us_corporate_actions"
    before = left.get(key, [])
    after = right.get(key, [])
    changes = []
    if before != after:
        base_fills = [json.loads(line) for line in (paths[0] / "artifacts/fills.jsonl").read_text().splitlines()]
        base_actions = read(paths[0] / "artifacts/corporate_action_journal.json")
        for original, revised in zip(before, after, strict=True):
            if original == revised:
                continue
            symbol, date = original["symbol"], original["date"]
            assert (symbol, date) == (revised["symbol"], revised["date"])
            assert original["kind"] == "unsupported" and revised["kind"] == "dividend"
            assert not any(a["symbol"] == symbol and a["processed_session"] <= date
                           and a["kind"] != "dividend" for a in base_actions)
            assert not any(a.get("child") == symbol and a["processed_session"] <= date for a in base_actions)
            quantity = sum(f["signed_quantity"] for f in base_fills
                           if f["symbol"] == symbol and f["timestamp"][:10] < date)
            assert quantity == 0, (symbol, date, quantity)
            changes.append(dict(symbol=symbol, date=date, baseline_shares_at_event=quantity,
                                verified_cash_event=revised))
    return changes


def comparisons(protocol, cases, factors):
    comparisons, uncertainty, gates, missing = [], [], {}, []
    settings = protocol["uncertainty"]
    family = settings["local_comparisons"]
    for cohort, rules in protocol["cohorts"].items():
        tests, primary, monthly, claim_parity = [], [], {}, {}
        for cost in protocol["costs"]:
            for policy in rules["policies"]:
                gross = cases.get((cohort, policy, cost, "gross"))
                zero = cases.get((cohort, policy, cost, "zero"))
                claim_parity[policy, cost] = (not compare(gross, zero, ("equity.csv",))["different"]
                                              if gross and zero else None)
            for claim in protocol["claim_scenarios"]:
                pair = [(cohort, policy, cost, claim) for policy in rules["policies"]]
                missing.extend(key for key in pair if key not in cases)
                if not all(key in cases for key in pair):
                    continue
                baseline, candidate = (cases[key] for key in pair)
                changes = input_parity(baseline, candidate)
                a, b = (read(Path(row["run_dir"]) / "independent_selection_audit.json")
                        for row in (baseline, candidate))
                assert len(a) == len(b) == rules["decisions"]
                assert all(x["execution"] == y["execution"] for x, y in zip(a, b, strict=True))
                dc = candidate["calendar_cagr"] - baseline["calendar_cagr"]
                dd = candidate["max_drawdown"] - baseline["max_drawdown"]
                tests.append(dict(cohort=cohort, cost=cost, claim=claim, baseline=baseline["key"],
                                  candidate=candidate["key"], delta_cagr=dc, delta_drawdown=dd,
                                  economic_pass=dc > 0 and dd >= 0, affected_control_events=changes,
                                  selected_set_differences=sum(x["selected"] != y["selected"]
                                                               for x, y in zip(a, b, strict=True))))
                if claim != settings["primary_claim"] and all(claim_parity[p, cost] for p in rules["policies"]):
                    continue
                r, years = monthly_series(candidate, rules["decisions"])
                s, other = monthly_series(baseline, rules["decisions"])
                assert years == other and r.index.equals(s.index)
                monthly[f"volume_blend_{cost}_{claim}"] = r
                monthly[f"baseline_{cost}_{claim}"] = s
                for block in [settings["main_months"], *settings["sensitivity_months"]]:
                    item = paired_block_bootstrap(r, s, block_length=block, n_bootstrap=settings["draws"],
                                                  annualization=len(r) / years, confidence=.95,
                                                  seed=settings["seed"], family_sizes=(1, family))
                    assert abs(item["cagr_spread"] - dc) < 1e-10
                    is_primary = claim == settings["primary_claim"] and block == settings["main_months"]
                    uncertainty.append(dict(cohort=cohort, cost=cost, claim=claim, primary=is_primary, result=item))
                    if is_primary:
                        primary.append(next(i["positive_lower_bound"] for i in item["intervals"]
                                            if i["family_size"] == family))
        if monthly:
            pd.DataFrame(monthly).to_csv(HERE / f"{cohort}_monthly_native_returns.csv")
        comparisons.extend(tests)
        economic = all(r["economic_pass"] for r in tests) if len(tests) == 4 else None
        significance = all(primary) if len(primary) == 2 else None
        predictive = factors[cohort]["passed"]
        gates[cohort] = dict(predictive=predictive, economic=economic, uncertainty=significance,
                             passed=predictive and economic is True and significance is True,
                             cash_scenario_nav_identical={f"{p}/{c}": v for (p, c), v in claim_parity.items()})
    return comparisons, uncertainty, gates, sorted(missing)


def main():
    parser = ArgumentParser()
    parser.add_argument("batches", nargs="+")
    args = parser.parse_args()
    protocol = read(HERE / "protocol.json")
    runtime = HERE / "runtime"
    verified = [read(runtime / batch / "verified.json") for batch in args.batches]
    rows = [r for v in verified for r in v["accounts"]]
    cases = {(r["cohort"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    assert len(rows) == len(cases)
    factors = factor_checks(protocol, runtime)
    matches, stats, gates, missing = comparisons(protocol, cases, factors)
    attempts = sum(v["attempts"] for v in verified)
    failures = [r for v in verified for r in v["failures"]]
    assert attempts == len(rows) + len(failures)
    save(HERE / "results.json", dict(attempts=attempts, actual_benches=len(rows), accounts=rows,
         missing_primary_accounts=missing, failure_attempts=failures, batches=args.batches,
         full_financial_parity=[row for v in verified for row in v["full_control_comparisons"]],
         factor_evidence=factors, economic_comparisons=matches, uncertainty=stats, gates=gates,
         independent_oos=False, production_eligible=False, broader_goal_complete=False))
    print("EVALUATED", len(rows), "native benches;", len(failures), "failed attempts;", len(missing), "missing cases")
    for cohort, gate in gates.items():
        print(cohort, gate)


if __name__ == "__main__":
    main()
