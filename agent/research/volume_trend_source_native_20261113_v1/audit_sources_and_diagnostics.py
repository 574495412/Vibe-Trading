"""Read-only source readiness and independent native-diagnostic arithmetic."""
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def save(p, data):
    Path(p).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def main():
    plan = read(HERE.parent / "quarterly_earnings_inputs_20261105_v1/readiness_plan_v2.json")
    tags = ["IncomeLossFromContinuingOperations", "IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest", "NetIncomeLoss", "ProfitLoss", "EarningsPerShareDiluted"]
    tag_counts, quarters, sources, unavailable = Counter(), Counter(), {}, []
    for cik in sorted(plan["issuer_members"]):
        p = HERE.parent / "broad_universe_source_audit_20261105_v1/sec_raw" / cik / "companyfacts.json"
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        sources[str(p)] = digest
        try:
            gaap = read(p)["facts"]["us-gaap"]
        except (ValueError, KeyError):
            unavailable.append(str(p))
            continue
        for tag in tags:
            if tag in gaap:
                tag_counts[tag] += 1
            facts = [r for rows in gaap.get(tag, {}).get("units", {}).values() for r in rows]
            if any(r.get("start") and r.get("end") and 75 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days + 1 <= 105 and r.get("form") in {"10-Q", "10-K"} for r in facts):
                quarters[tag] += 1
    save(HERE / "earnings_streak_source_admission.json", dict(
        scope="Cached SEC companyfacts only; tag presence is not as-of quarterly sequence or Compustat equivalence",
        issuer_count=len(plan["issuer_members"]), source_file_hashes=sources,
        issuers_with_any_tag=dict(tag_counts), issuers_with_any_direct_quarter=dict(quarters),
        unavailable_sources=unavailable, original_Compustat_ibq_contract_admitted=False,
        original_analyst_surprise_streak_contract_admitted=False,
        source_NumEarnIncrease_missing_growth_is_positive=True,
        source_NumEarnIncrease_nine_or_more_positive_growths_maps_to_zero=True,
        source_NumEarnIncrease_exact_eight_requires_nonpositive_ninth=True,
        source_NumEarnIncrease_not_original_analyst_surprise_streak_replication=True,
        financial_factor_computed=False, new_registry_definitions=0,
        factor_analysis_calls=0, native_accounts=0, actual_benches=0,
        conclusion="Reject source-input admission; no net-income/EPS proxy or missing-positive substitution",
    ))
    counts, max_error, ic_errors = 0, 0., []
    for split in ["all", "first_half", "second_half"]:
        folder = HERE / "runtime" / split
        f = pd.read_csv(folder / "factor.csv", index_col=0)
        r = pd.read_csv(folder / "returns.csv", index_col=0)
        nav = pd.read_csv(folder / "analysis/group_equity.csv", index_col=0)
        ics, running = [], np.ones(5)
        for day in nav.index:
            frame = pd.DataFrame({"factor": f.loc[day], "label": r.loc[day]}).dropna()
            order = frame.sort_values("factor", kind="stable")
            edges = np.linspace(1, len(order), 6)[1:]
            groups = np.searchsorted(edges, np.arange(1, len(order) + 1), side="left")
            for group in range(5):
                mean_return = sum(float(v) for v in order.label.to_numpy()[groups == group]) / int((groups == group).sum())
                running[group] *= 1 + mean_return
                observed = nav.at[day, f"Group_{group+1}"]
                error = abs(observed - running[group])
                assert error < 1e-12
                max_error = max(max_error, error)
                counts += 1
            ics.append(float(spearmanr(frame.factor, frame.label).statistic))
        reported = read(folder / "analysis/ic_summary.json")
        actual = dict(ic_mean=float(np.mean(ics)), ic_std=float(np.std(ics, ddof=1)), ir=float(np.mean(ics)/np.std(ics, ddof=1)), ic_positive_ratio=float(np.mean(np.array(ics) > 0)))
        for key, value in actual.items():
            assert abs(value - reported[key]) < .000051, (split, key, value, reported[key])
        ic_errors.append(dict(split=split, independent=actual, reported=reported))
    assert counts == 420
    save(HERE / "independent_diagnostic_verification.json", dict(native_group_nav_points=counts, max_absolute_group_nav_error=max_error, IC_checks=ic_errors, account_returns_not_computed=True))
    print("INDEPENDENT_DIAGNOSTICS", counts, "group points;source income streak rejected;issuers", len(sources))


if __name__ == "__main__":
    main()
