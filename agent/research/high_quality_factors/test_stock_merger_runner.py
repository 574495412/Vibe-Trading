"""End-to-end stock-merger fixture; does not use observed market prices."""

import pandas as pd

from research.high_quality_factors.account_export import export_research_run, verify_research_export
from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.research_runner import run_research_fixture, summarize_research_run
from research.high_quality_factors.test_research_runner import generated_inputs


def test_runner_and_export_preserve_stock_merger(generated_inputs, tmp_path):
    raw_open, raw_close, adjusted, membership, known_at, openings, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    raw_open, raw_close, adjusted, membership = (x.copy() for x in (raw_open, raw_close, adjusted, membership))
    idx = raw_close.index
    ex = idx[idx.tz_convert("America/New_York").date == pd.Timestamp("2015-02-02").date()][0]
    prior = idx[idx.get_loc(ex) - 1]
    for panel in (raw_open, raw_close, adjusted):
        panel.loc[ex:, "C"] = float("nan")
    membership.loc[ex:, "C"] = False
    delivery = pd.Timestamp("2015-02-04 10:00", tz="America/New_York").tz_convert("UTC")
    event = CorporateAction("C", "stock_merger", ex, prior, 0., successor_id="A", stock_ratio=.2,
                            stock_available_at=delivery)
    result = run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, openings,
                                  corporate_actions=[*actions, event], trade_status=trade_status,
                                  trade_status_known_at=trade_known_at)
    assert summarize_research_run(result)["evaluation"]["status"] == "UNKNOWN"
    for account in (result.candidate, result.benchmark):
        merger = account.events[account.events.kind == "stock_merger"].iloc[0]
        assert merger.shares_before > 0 and merger.shares_after == 0
        assert account.stock_receivables.at[ex, "A"] > 0
        assert (account.events.kind == "stock_delivery").any()
    assert result.candidate_arithmetic_audit["arithmetic"] == "pass"
    assert result.benchmark_strategy_audit["strategy_conformance"] == "pass"
    destination = tmp_path / "stock-merger-account"
    export_research_run(result, destination)
    assert verify_research_export(destination)["status"] == "VERIFIED_LOCAL_BYTES_ONLY"
    restored = pd.read_parquet(destination / "candidate_events.parquet")
    merger = restored.loc[restored.kind == "stock_merger"].iloc[0]
    assert merger.stock_ratio == .2 and pd.isna(merger.pay_date)
