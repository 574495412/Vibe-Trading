"""Independent input checks and reconciliation ledger, never a portfolio engine."""
from pathlib import Path
from fractions import Fraction
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml
from prepare import HERE, read, freeze, sha


def main():
    protocol = read(HERE / "protocol.json")
    for file in ("source_references.json", "identity_source_references.json"):
        for path, digest in read(HERE / file).items():
            assert sha(path) == digest, path
    inventory = read(HERE / "inventory.json")
    assert sha(inventory["raw_subset_path"]) == inventory["raw_subset_sha256"]
    raw = pd.read_parquet(inventory["raw_subset_path"])
    assert len(raw) == 503705 and not raw.duplicated(["ticker", "date"]).any()
    panel = pd.read_csv(HERE / "runtime/published_adjusted_close_candidates.csv", index_col=0, parse_dates=True, float_precision="round_trip")
    close = pd.read_csv(HERE / "runtime/published_close_candidates.csv", index_col=0, parse_dates=True, float_precision="round_trip")
    members = read(protocol["members"])["rows"]
    assert list(panel) == [r["symbol"] + ".US" for r in members]
    assert panel.shape == close.shape == (1008, 505)
    grid = xcals.get_calendar("XNYS").sessions_in_range("2019-01-02", "2022-12-30")
    assert panel.index.equals(grid) and close.index.equals(grid)
    for symbol, spec in protocol["mapping"].items():
        source = raw.loc[raw.ticker.eq(spec["label"])].set_index("date").sort_index()
        for field, result in [("adj_close", panel), ("close", close)]:
            expected = source[field].reindex(grid)
            np.testing.assert_allclose(result[symbol + ".US"], expected, rtol=0, atol=1e-12, equal_nan=True)
    initial = panel.loc["2020-01-02":"2020-12-31"]
    incomplete = initial.columns[initial.isna().any()].str.removesuffix(".US").tolist()
    assert incomplete == ["CARR", "OTIS", "VNT"]
    identity = read(HERE / "identity_crosswalk.json")["rows"]
    assert len(identity) == 23 and all(r["primary_class_evidence"] for r in identity)
    assert all(not r["total_return_or_account_admitted"] for r in identity)
    plan = read(HERE / "ir_repair_plan.json")
    ir = read(HERE / "ir_native_input_review.json")
    assert sha(ir["output_path"]) == ir["output_sha256"] and sha(ir["bridge_path"]) == ir["bridge_sha256"]
    before = yaml.safe_load(Path(read(HERE / "inventory_plan.json")["price_bridge"]).read_text())["sources"]
    after = yaml.safe_load(Path(ir["bridge_path"]).read_text())["sources"]
    assert len(before) == len(after) == 505
    changes = [(a["symbol"], b["symbol"]) for a,b in zip(before,after,strict=True) if a != b]
    assert changes == [("IR.US", "IR.US")]
    original = pd.read_csv(plan["old_quote_path"], index_col=0, parse_dates=True, float_precision="round_trip")
    gdi = pd.read_csv(plan["prefix"], index_col=0, parse_dates=True, float_precision="round_trip")
    repaired = pd.read_csv(ir["output_path"], index_col=0, parse_dates=True, float_precision="round_trip")
    pd.testing.assert_frame_equal(repaired.loc[:"2020-02-28"], gdi.loc[:"2020-02-28"], check_freq=False)
    pd.testing.assert_frame_equal(repaired.loc["2020-03-02":], original.loc["2020-03-02":], check_freq=False)
    assert len(repaired.loc[:"2020-02-28"]) == 292
    # Full diagnostic ledger preserves unresolved provider differences rather
    # than fitting a ratio, overwriting prices, or deleting the security.
    differences = []
    for source in after:
        frame = pd.read_csv(source["path"], index_col=0, parse_dates=True, float_precision="round_trip").reindex(grid)
        symbol = source["symbol"]
        quote = frame.close / frame.close.shift(1) - 1
        provider = close[symbol] / close[symbol].shift(1) - 1
        mask = (quote - provider).abs().gt(.0001)
        for date in grid[mask]:
            differences.append(dict(symbol=symbol, date=str(date.date()),
                native_quote_growth=float(quote.loc[date]), publisher_quote_growth=float(provider.loc[date]),
                difference=float(quote.loc[date]-provider.loc[date]), source_path=source["path"],
                primary_or_publisher_error_not_inferred=True))
    freeze(HERE / "quote_growth_differences.json", dict(rows=differences, count=len(differences),
        threshold=.0001, repaired_IR_mismatches=sum(r["symbol"] == "IR.US" for r in differences),
        no_unverified_rescaling_or_replacement=True))
    component_checks = []
    if (HERE / "parent_component_review.json").exists():
        for symbol, case in read(read(HERE / "parent_component_review.json")["cases_path"]).items():
            data = case["inputs"]
            previous = data["previous_quote"]
            p = pd.read_csv(previous["source_path"], index_col=0, parse_dates=True, float_precision="round_trip").at[pd.Timestamp(previous["date"]),"close"]
            value = 0.
            for leg in case["event"]["legs"]:
                source = data["end_quotes"][leg["security_id"]]
                assert sha(source["source_path"]) == source["source_sha256"]
                price = pd.read_csv(source["source_path"], index_col=0, parse_dates=True, float_precision="round_trip").at[pd.Timestamp(source["date"]),"close"]
                value += price * float(Fraction(leg["quantity_numerator"], leg["quantity_denominator"]))
            np.testing.assert_allclose(value/p-1, case["conditional_result"]["gross_security_return"], rtol=0, atol=1e-12)
            assert case["strict_result"]["gross_security_return"] is None
            assert case["historical_asof_rejection"]["incomplete_reason"] == "facts_not_available_by_asof"
            component_checks.append(symbol)
    prior_cases_path = HERE.parent / "us_pre2021_complex_return_inputs_20261111_v1/runtime/event_inputs_v2/cases.json"
    prior_cases = read(prior_cases_path)
    prior_comparisons = []
    for symbol, case in prior_cases.items():
        event = case["event"]
        key = symbol + ".US"
        growth_value = panel.at[pd.Timestamp(event["date"]),key] / panel.at[pd.Timestamp(event["previous_session"]),key] - 1
        expected = case["conditional_result"]["gross_security_return"]
        assert abs(growth_value - expected) < 1e-6, symbol
        prior_comparisons.append(dict(symbol=symbol, date=event["date"], full_release_adjusted_growth=float(growth_value),
            prior_conditional_native_component=float(expected), difference=float(growth_value-expected),
            ordinary_cash_absence_certified=False))
    freeze(HERE / "prior_component_comparison.json", dict(prior_cases_path=str(prior_cases_path),
        prior_cases_sha256=sha(prior_cases_path), comparisons=prior_comparisons,
        previous_native_input_outputs_reused_not_new_account_runs=True))
    growth = read(HERE / "growth_review_leads.json")["rows"]
    cash_mismatches = [r for r in growth if r["difference"] is not None and abs(r["difference"]) > .0001]
    checked_events = {(r["symbol"],r["date"]) for r in prior_comparisons}
    if (HERE / "parent_component_review.json").exists():
        checked_events.update((r["symbol"],r["event_date"]) for r in read(HERE / "parent_component_review.json")["rows"])
    unresolved = [dict(symbol=r["symbol"],date=r["date"]) for r in cash_mismatches if (r["symbol"],r["date"]) not in checked_events]
    freeze(HERE / "remaining_non_cash_review.json", dict(review_leads=22,
        conditional_stock_component_matches=22-len(unresolved), unresolved_event_dates=unresolved,
        all_ordinary_cash_absence_still_not_independently_certified=True))
    freeze(HERE / "verification_v2.json", dict(original_members=505, raw_rows_verified=len(raw),
        exact_publisher_values_preserved=True, no_missing_values_imputed=True, initial_windows_complete=502,
        initial_window_exceptions=incomplete, primary_identity_crosswalks=23,
        native_IR_replaced_wrong_issuer_rows=292, unchanged_other_members=504, IR_suffix_unchanged=True,
        remaining_native_vs_publisher_growth_differences=len(differences),
        simple_cash_identity_review_events=len(cash_mismatches),
        large_adjusted_growth_only=len(growth)-len(cash_mismatches),
        native_distribution_components_independently_reconciled=component_checks,
        prior_native_components_reconciled_against_full_release=len(prior_comparisons),
        non_cash_review_events_with_conditional_component_match=22-len(unresolved), unresolved_non_cash_review_events=len(unresolved),
        ordinary_cash_absence_not_certified=True, factor_analysis_calls=0, actual_native_strategy_accounts=0,
        full_strategy_universe_ready=False, production_eligible=False))
    print("AUDITED505 source columns;502 initial candidate windows; IR292 source rows repaired; component checks", component_checks)


if __name__ == "__main__":
    main()
