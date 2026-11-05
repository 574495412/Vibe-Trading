"""Full-calendar synthetic runner and export smoke check for stock spin-offs."""

import pandas as pd

from research.high_quality_factors.account_export import export_research_run, verify_research_export
from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.research_runner import run_research_fixture, summarize_research_run
from research.high_quality_factors.test_research_runner import generated_inputs


def test_full_runner_and_account_export_preserve_stock_spinoff(generated_inputs, tmp_path):
    raw_open, raw_close, adjusted, membership, known_at, openings, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    idx = raw_close.index
    local_day = idx.tz_convert("America/New_York").date
    ex = idx[local_day == pd.Timestamp("2015-02-02").date()][0]
    prior = idx[idx.get_loc(ex) - 1]
    delivery = pd.Timestamp("2015-02-04 10:00", tz="America/New_York").tz_convert("UTC")
    event = CorporateAction("C", "stock_spinoff", ex, prior, 0., successor_id="A", stock_ratio=.2,
                            stock_available_at=delivery, entitlement_policy="previous_close_no_due_bill")
    run = run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, openings,
                               corporate_actions=[*actions, event], trade_status=trade_status,
                               trade_status_known_at=trade_known_at)
    summary = summarize_research_run(run)
    assert summary["evaluation"]["status"] == "UNKNOWN"
    for account in (run.candidate, run.benchmark):
        stock_action = account.events[account.events.kind == "stock_spinoff"].iloc[0]
        assert stock_action.entitlement_policy == "previous_close_no_due_bill"
        assert stock_action.shares_after == stock_action.shares_before > 0
        assert account.stock_receivables.at[ex, "A"] > 0
        assert (account.events.kind == "stock_delivery").any()
    assert run.candidate_arithmetic_audit["arithmetic"] == "pass"
    assert run.benchmark_strategy_audit["strategy_conformance"] == "pass"
    destination = tmp_path / "spinoff-account"
    export_research_run(run, destination)
    assert verify_research_export(destination)["status"] == "VERIFIED_LOCAL_BYTES_ONLY"
    restored = pd.read_parquet(destination / "candidate_events.parquet")
    assert restored.loc[restored.kind == "stock_spinoff", "entitlement_policy"].iloc[0] == "previous_close_no_due_bill"
