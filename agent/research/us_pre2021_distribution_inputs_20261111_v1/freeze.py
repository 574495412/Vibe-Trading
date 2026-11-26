"""Freeze all remaining events and a dependency-based review order, not selection."""
import csv
from common import HERE, STUDIES, ROOT, PRIOR, read, freeze, sha


def main():
    leads = read(PRIOR / "remaining_non_cash_review.json")["unresolved_event_dates"]
    path = STUDIES / "broad_security_lifecycle_20261105_v1/github_source/spinoffs.csv"
    rows = list(csv.DictReader(path.open()))
    events = []
    for lead in leads:
        row, = [r for r in rows if r["ticker"] == lead["symbol"] and r["ex_date"] == lead["date"]]
        events.append(dict(**lead, publisher_lead=row,
            review_priority="current2020plus_history" if lead["date"] >= "2020-01-01" else "earlier_history_retained",
            legal_ratio_verified=False, data_gap_does_not_remove_member=True))
    owners = [ROOT / "agent/backtest/loaders/equity_return_inputs.py", ROOT / "agent/backtest/loaders/ticker_lineage_inputs.py",
        ROOT / "agent/src/factors/registry.py", ROOT / "agent/src/factors/zoo/core/momentum_252_21.py",
        ROOT / "agent/src/factors/zoo/core/momentum_acceleration_231_21.py"]
    protocol = dict(purpose="Finish sourced distribution-return inputs for unchanged pre2021-cohort candidate before predictive and account evaluation",
        events=events, all_events_retained=17, original_members_retained=505,
        source_leads_path=str(path), source_leads_sha256=sha(path),
        prior_input_checkpoint=str(PRIOR / "completion.json"), prior_checkpoint_sha256=sha(PRIOR / "completion.json"),
        initial_decision="2020-12-31", candidate_account_period=["2021-01-04","2022-12-30"],
        policy="Do not tune signals, quantities or weights to achieve return agreement; legal fractions must come from primary terms",
        dependency_check="Test actual native factor prefix dependence before deciding whether2019 events block current candidate",
        unknown_cash_policy="Strict unknown stays missing; explicit publisher-zero conditional gross input kept separate",
        price_units_policy="Observe native quotes; do not multiply vendor adjustment factors into legal shares or infer rescaling from fitted prices",
        source_clock_policy="Record dated original-source clock models separately from current capture and historical vintage certification",
        owner_hashes={str(p):sha(p) for p in owners}, head="915f2713e2d5476a26663c69f32c5a9a1d4bea64",
        factor_analysis_not_yet_run=True, native_strategy_accounts=0, orders_enabled=False, production_eligible=False)
    freeze(HERE / "protocol.json", protocol)
    print("FROZEN17 events;11 dates2020plus,6 earlier dates retained;505 members unchanged")


if __name__ == "__main__":
    main()
