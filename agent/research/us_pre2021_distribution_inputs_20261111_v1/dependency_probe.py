"""Native numerical dependency probe; these are not validated factor exposures."""
import pandas as pd
import numpy as np
import exchange_calendars as xcals
from src.factors.registry import Registry
from common import HERE, ROOT, PRIOR, read, freeze, sha


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["owner_hashes"].items():
        assert sha(path) == digest
    path = PRIOR / "runtime/published_adjusted_close_candidates.csv"
    prices = pd.read_csv(path, index_col=0, parse_dates=True)
    cal = xcals.get_calendar("XNYS")
    decisions = pd.DatetimeIndex([d for d in cal.sessions_in_range("2020-12-31", "2022-11-30") if cal.next_session(d).month != d.month])
    changed = prices.copy()
    prefix = changed.index < "2020-01-01"
    changed.loc[prefix] = changed.loc[prefix].mul(np.linspace(0.7, 4.3, int(prefix.sum())), axis=0)
    registry = Registry()
    results = []
    for factor in ["core_momentum_252_21", "core_momentum_acceleration_231_21"]:
        def calculate(close):
            # Deliberately virtual inputs for a dependency check. They make
            # no claim that actual raw-share dividends are zero or splits1.
            panel = dict(close=close)
            if factor == "core_momentum_252_21":
                panel.update(cash_dividend=close * 0, split_ratio=close * 0 + 1)
            return registry.compute(factor, panel).reindex(decisions)
        original = calculate(prices)
        mutated = calculate(changed)
        pd.testing.assert_frame_equal(original, mutated, check_exact=True)
        # An input inside the intended window must change at least one
        # nonmissing output: this catches a vacuous all-NaN/no-op check.
        positive_control = prices.copy()
        positive_control.loc["2020-09-30"] *= 1.7
        controlled = calculate(positive_control)
        changed_cells = int((original.notna() & controlled.notna() & original.ne(controlled)).sum().sum())
        assert changed_cells > 0
        results.append(dict(factor_id=factor, decisions=len(decisions), original_columns=len(original.columns),
            finite_initial=int(np.isfinite(original.iloc[0]).sum()),
            outside2019_nonconstant_mutation_changes=0, within_window_positive_control_changed_cells=changed_cells,
            owner_minimum_dependency_first_session="2020-01-02" if factor == "core_momentum_252_21" else str(cal.sessions_window(decisions[0], -231)[0].date()),
            valid_factor_exposures_claimed=False))
    filing_owner = ROOT / "agent/research/early_corporate_actions_native_20261111_v1/legacy_filing_inputs.py"
    # The actual filing helper selects known events in the previous90 days
    # and their four close endpoints. This alone does not certify the new
    # cohort's original CIK schedules, which remain an integration task.
    first_cutoff = cal.session_close(decisions[0])
    earliest = first_cutoff - pd.Timedelta(days=90)
    freeze(HERE / "dependency_review.json", dict(price_source=str(path), price_source_sha256=sha(path),
        protocol_sha256=sha(HERE / "protocol.json"), native_registry_calls=6, results=results,
        filing_owner=str(filing_owner), filing_owner_sha256=sha(filing_owner), filing_known_event_lower_clock=str(earliest),
        filing_preceding_close_sessions=3, new_cohort_filing_manifest_not_yet_admitted=True,
        earlier2019_events_retained=6, earlier2019_events_do_not_enter_frozen_2021plus_price_factor_windows=True,
        not_a_general_factor_library_or2019_account_clearance=True, factor_analysis_calls=0, actual_native_accounts=0))
    print("NATIVE_DEPENDENCY6 Registry calls:2019 mutations unchanged; within-window controls change outputs; no predictive evaluation")


if __name__ == "__main__":
    main()
