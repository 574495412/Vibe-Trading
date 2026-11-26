"""Conservative reporting of search risk; not an additional account engine."""

import sys

import pandas as pd
from scipy.stats import ttest_1samp

from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from src.quantlib.multipletesting import benjamini_hochberg


def main():
    folder = HERE / "runtime/main_v1"
    receipts = read(folder / "factor_receipts.json")
    tests = []
    for row in receipts:
        n = row["result"].get("ic_count", 0)
        p_value = 1.0
        if row["result"]["status"] == "ok" and n >= 12:
            path = folder / row["market"] / str(row["horizon"]) / f"offset_{row['offset']}" / row["split"] / "artifacts/factor" / row["factor"] / "ic_series.csv"
            ic = pd.read_csv(path, index_col=0).iloc[:, 0]
            assert len(ic) == n
            p_value = float(ttest_1samp(ic, 0.0).pvalue)
        tests.append({"market": row["market"], "horizon": row["horizon"], "offset": row["offset"],
                      "split": row["split"], "factor": row["factor"], "n": n, "two_sided_t_p": p_value})
    corrected = benjamini_hochberg([x["two_sided_t_p"] for x in tests], fdr=0.05)
    for row, q, rejected in zip(tests, corrected.adjusted_p_values, corrected.rejected, strict=True):
        row.update(bh_adjusted_p=float(q), bh_reject=bool(rejected))
    selected = [x for x in tests if (x["market"], x["horizon"], x["split"], x["factor"]) ==
                ("HK", 21, "all", "core_momentum_acceleration_231_21")]
    save(HERE / "selection_risk.json", {
        "tests": len(tests), "bh_fdr": 0.05, "bh_rejections": corrected.n_rejected,
        "selected_followup": selected,
        "assumptions": "Supplemental two-sided Student t tests treat nonoverlap IC as independent observations. Serial dependence can invalidate these p-values; BH additionally needs appropriate dependence conditions. These are diagnostic sensitivity checks, not independent OOS, a guarantee of controlled realized FDR, or deployment qualification. n<12/failed tests retained in the full 1680-test family with p=1.",
        "selection_was_not_preregistered_under_this_statistical_rule": True,
        "source_hashes": {str(p): sha(p) for p in [HERE / "selection_risk.py", ROOT / "agent/src/quantlib/multipletesting.py"]},
    })
    pd.DataFrame(tests).to_csv(HERE / "selection_risk_tests.csv", index=False)
    print("native_BH_tests", len(tests), "rejections", corrected.n_rejected, "selected", selected)


if __name__ == "__main__":
    main()
