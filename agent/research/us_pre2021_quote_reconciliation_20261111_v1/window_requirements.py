"""Map quote exceptions to the frozen baseline's actual observation windows.

This profiles available source observations only. It neither computes alpha
scores nor turns source coverage into tradability or corporate-action approval.
"""
import json
from pathlib import Path
import exchange_calendars as xcals
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha


def main():
    review = read(HERE / "cohort_candidate_review.json")
    bridge = yaml.safe_load(Path(review["bridge_path"]).read_text())
    calendar = xcals.get_calendar("XNYS")
    sessions = calendar.sessions_in_range("2019-01-01", "2022-12-31")
    decisions = pd.DatetimeIndex([d for d in calendar.sessions_in_range("2020-12-31", "2022-11-30") if calendar.next_session(d).month != d.month])
    assert len(decisions) == 24
    availability = {}
    for entry in bridge["sources"]:
        source = pd.read_csv(entry["path"], index_col=0, parse_dates=True)
        # Native baseline preparation uses 253 consecutive observed sessions;
        # a label window is not a monthly holding/rebalance period.
        close = source.close.reindex(sessions)
        availability[entry["symbol"]] = close.gt(0).rolling(253, min_periods=253).sum().eq(253).reindex(decisions)
    panel = pd.DataFrame(availability, index=decisions)
    out = HERE / "runtime/window_requirements_v1"
    out.mkdir(exist_ok=False)
    panel.astype(int).to_csv(out / "source_window_availability.csv", index_label="date")
    first = decisions[0]
    first_required = sessions[sessions.get_loc(first) - 252]
    first_missing = panel.columns[~panel.loc[first]].tolist()
    exceptions = {r["symbol"]:r for r in review["remaining_quote_exceptions"]}
    prefixes = []
    for symbol, row in exceptions.items():
        if not row["missing_prefix"]:
            continue
        code = symbol + ".US"
        prefixes.append(dict(symbol=symbol, source_first=row["first"],
            initial_253_session_price_window_available=bool(panel.at[first, code]),
            initial_required_first_session=str(first_required.date()),
            available_decisions=int(panel[code].sum()),
            first_available_decision=str(panel.index[panel[code]][0].date()) if panel[code].any() else None,
            legitimate_listing_or_provider_gap_not_yet_classified=True))
    factor_paths = [ROOT / "agent/src/factors/zoo/core/momentum_252_21.py",
                    ROOT / "agent/src/factors/zoo/core/momentum_acceleration_231_21.py",
                    HERE.parent / "early_corporate_actions_native_20261111_v1/prepare.py"]
    save(HERE / "research_window_requirements.json", dict(initial_decision=str(first.date()),
        initial_required_first_session=str(first_required.date()), price_observations_required=253,
        calendar_decisions=24, total_member_decision_cells=int(panel.size),
        covered_source_member_decision_cells=int(panel.to_numpy().sum()),
        coverage_by_decision={str(d.date()):int(panel.loc[d].sum()) for d in panel.index},
        initial_source_window_unavailable=first_missing, prefix_reviews=prefixes,
        prefix_gaps_not_affecting_initial_window=sum(r["initial_253_session_price_window_available"] for r in prefixes),
        all_505_columns_preserved=True, quotes_not_forward_filled=True,
        output_role="Source coverage diagnostic only; not a tradability mask or new factor selection",
        signal_or_account_returns_computed=False, full_strategy_admission=False,
        owning_source_sha256={str(p):sha(p) for p in factor_paths}))
    print("RESEARCH_WINDOWS", int(panel.to_numpy().sum()), "of", int(panel.size),
        "source stock-months; initial", int(panel.iloc[0].sum()), "of", len(panel.columns), flush=True)


if __name__ == "__main__":
    main()
