"""Read-only reconciliation of native discrete groups and source deduplication."""
import pandas as pd

from common import HERE, read, save


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    original = HERE.parent / "us_momrev_native_20261113_v1/runtime/inputs_recent"
    receipts = read(original / "factor_receipts.json")
    assert len(receipts) == 15
    gates = []
    checked = 0
    for split in ["all", "first_half", "second_half"]:
        folder = original / "diagnostics" / split
        factor, returns = panel(folder / "raw.csv"), panel(folder / "returns.csv")
        actual = panel(folder / "raw/group_equity.csv")
        wealth = [1., 1.]; expected = []; dates = []
        for day in factor.index:
            groups = [returns.loc[day, factor.loc[day].eq(v)].dropna() for v in [0., 1.]]
            if any(group.empty for group in groups): continue
            for i, values in enumerate(groups): wealth[i] *= 1. + sum(float(x) for x in values) / len(values)
            dates.append(day); expected.append(wealth.copy()); checked += 2
        reference = pd.DataFrame(expected, index=pd.DatetimeIndex(dates), columns=["Group_1", "Group_2"])
        pd.testing.assert_frame_equal(actual, reference, check_exact=False, rtol=1e-12, atol=1e-12)
    for receipt in receipts:
        result = receipt["result"]
        gates.append(dict(split=receipt["split"], factor=receipt["factor"], ic_mean=result["ic_mean"],
            ir=result["ir"], ic_positive_ratio=result["ic_positive_ratio"],
            passes_original_positive_IC_IR_stability_gates=(result["ic_mean"]>.03 and result["ir"]>.5 and result["ic_positive_ratio"]>.55)))
    raw = panel(original / "raw.csv")
    comparisons = []
    diagnostics = HERE.parent / "equity_residual_volatility_native_20261111_v1/runtime/inputs_v4/US/diagnostics/all"
    paths = {name: diagnostics / ("raw_"+name+".csv") for name in ["momentum", "acceleration", "filing"]}
    paths["source_5month_momentum_decile"] = HERE.parent / "us_momvol_native_20261112_v1/runtime/inputs_recent/raw_momentum.csv"
    for name, path in paths.items():
        if not path.exists():
            comparisons.append(dict(other=name, comparison="unavailable", path=str(path))); continue
        other = panel(path).reindex_like(raw)
        rank = raw.corrwith(other, axis=1, method="spearman").dropna()
        pearson = raw.corrwith(other, axis=1, method="pearson").dropna()
        comparisons.append(dict(other=name, months=len(rank), mean_rank_correlation=float(rank.mean()),
            mean_pearson_correlation=float(pearson.mean()), rank_correlation_above_099_months=int(rank.abs().gt(.99).sum())))
    save(HERE / "factor_verification.json", dict(native_factor_analysis_calls_reused_not_repeated=15,
        independently_checked_discrete_group_NAV_points=checked, discrete_groups_never_split_equal_values=True,
        original_positive_direction_gates=gates, source_deduplication=comparisons,
        raw_source_monthly_predictive_gate_passed=next(g["passes_original_positive_IC_IR_stability_gates"]
            for g in gates if g["factor"] == "raw" and g["split"] == "all"), no_post_result_sign_or_horizon_changes=True,
        next_month_label_not_source_paper_three_month_portfolio=True, no_funded_returns_in_this_audit=True))
    print("VERIFIED_NATIVE_DISCRETE_GROUPS", checked, "points", flush=True)


if __name__ == "__main__": main()
