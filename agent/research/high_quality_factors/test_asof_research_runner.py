"""Full-calendar integration uses invented data and does not admit sources."""

from dataclasses import asdict, fields

import pandas as pd
import pytest

from research.high_quality_factors import asof_research_runner as runner_module
from research.high_quality_factors.asof_research_runner import run_asof_fixture, summarize_asof_run
from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.strategy_audit import audit_orders_from_scores
from research.high_quality_factors.test_research_runner import generated_inputs


@pytest.fixture(scope="module")
def integrated(generated_inputs):
    raw_open, raw_close, adjusted, membership, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    versions = adjusted.rename_axis(index="price_date", columns="id").stack().rename("adjusted_close").reset_index()
    versions["known_at"] = versions["price_date"]
    versions["revision_id"] = "original"
    versions["state"] = "value"
    idx = raw_close.index
    local = idx.tz_convert("America/New_York")
    first = idx[local.date == pd.Timestamp("2020-03-31").date()][0]
    second = idx[local.date == pd.Timestamp("2020-04-30").date()][0]
    assert idx.get_loc(second) - idx.get_loc(first) == 21
    revised = pd.DataFrame([{"id": "A", "price_date": first,
                             "known_at": pd.Timestamp("2020-04-15 16:00", tz="America/New_York"),
                             "revision_id": "later_correction", "state": "value",
                             "adjusted_close": adjusted.at[first, "A"] * 2}])
    # Normalize both columns to UTC without altering instants, preserving a
    # proper timezone-aware dtype for an append-only version stream.
    revised["price_date"] = pd.to_datetime(revised.price_date, utc=True)
    revised["known_at"] = pd.to_datetime(revised.known_at, utc=True)
    versions = pd.concat([versions, revised], ignore_index=True)
    result = run_asof_fixture(raw_open, raw_close, versions, membership, known, opening,
                              corporate_actions=actions, trade_status=trade_status,
                              trade_status_known_at=trade_known)
    return result, generated_inputs, first, second


def test_end_to_end_uses_each_signal_vintage_and_remains_unknown(integrated):
    result, _, first, second = integrated
    trace = result.asof.observations
    prior = trace[(trace.signal_date == first) & (trace.id == "A") & (trace.role == "current")].iloc[0]
    later = trace[(trace.signal_date == second) & (trace.id == "A") & (trace.role == "recent")].iloc[0]
    assert prior.price_date == later.price_date == first
    assert prior.revision_id == "original" and later.revision_id == "later_correction"
    assert result.candidate.selections[first] == ("C",)
    assert result.candidate.selections[second] == ("A",)
    assert result.signal_audit["signal_conformance"] == "pass"
    assert result.membership_audit["membership_conformance"] == "pass"
    assert result.membership_audit["cells_checked"] == len(result.signal_dates) * len(result.scores.columns)
    assert result.candidate_orders["order_conformance_given_scores"] == "pass"
    assert result.candidate_orders["signal_conformance"] == "requires_separate_audit"
    assert result.benchmark_orders["order_conformance_given_scores"] == "pass"
    assert result.candidate_ledger["arithmetic"] == result.benchmark_ledger["arithmetic"] == "pass"
    receipt = summarize_asof_run(result)
    assert receipt["status"] == result.evaluation.status == "UNKNOWN"
    assert len(result.signal_dates) == 252
    assert {"versions", "raw_open", "raw_close", "trade_status", "corporate_actions"} <= set(receipt["input_sha256"])
    assert {"asof.scores", "asof.reasons", "asof.observations", "asof.membership_audit", "asof.signal_audit", "candidate.orders", "benchmark.orders"} <= set(receipt["output_sha256"])
    assert {"asof_membership_audit.py", "asof_momentum.py", "asof_signal_audit.py", "strategy_audit.py", "asof_research_runner.py"} <= set(receipt["code_sha256"])
    assert receipt["membership_audit"] == result.membership_audit


def test_input_and_trace_mutation_cannot_retain_receipt(integrated):
    result, _, _, _ = integrated
    versions = result.input_frames["versions"]
    old = versions.at[0, "revision_id"]
    try:
        versions.at[0, "revision_id"] = "tampered"
        with pytest.raises(ValueError, match="input changed"):
            summarize_asof_run(result)
    finally:
        versions.at[0, "revision_id"] = old
    observations = result.asof.observations
    old = observations.at[0, "reason"]
    try:
        observations.at[0, "reason"] = "tampered"
        with pytest.raises(ValueError, match="output changed"):
            summarize_asof_run(result)
    finally:
        observations.at[0, "reason"] = old
    old = result.membership_audit["cells_checked"]
    try:
        result.membership_audit["cells_checked"] = 0
        with pytest.raises(ValueError, match="output changed"):
            summarize_asof_run(result)
    finally:
        result.membership_audit["cells_checked"] = old
    assert summarize_asof_run(result)["status"] == "UNKNOWN"


def test_conditional_order_audit_rejects_non_signal_injection_and_forgery(integrated):
    result, generated, _, _ = integrated
    _, raw_close, _, membership, known, _, actions, *_ = generated
    table = pd.DataFrame([asdict(a) for a in actions], columns=[f.name for f in fields(CorporateAction)])
    args = (result.execution_open, raw_close, membership, known)
    account = result.candidate
    tail = (account.daily, account.positions, account.orders, account.selections, account.events, table)
    changed = result.scores.copy()
    nonsignal = changed.index[0]
    changed.at[nonsignal, "A"] = 1.
    with pytest.raises(ValueError, match="outside frozen monthly signals"):
        audit_orders_from_scores(*args, changed, *tail, stock_receivables=account.stock_receivables)
    forged = account.orders.copy()
    forged.loc[0, "requested_shares"] += 1.
    with pytest.raises(ValueError, match="requested shares"):
        audit_orders_from_scores(*args, result.scores, account.daily, account.positions,
                                 forged, account.selections, account.events, table,
                                 stock_receivables=account.stock_receivables)


def test_all_missing_versions_cannot_create_a_signal_or_composite_pass(generated_inputs):
    raw_open, raw_close, _, membership, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    versions = pd.DataFrame({"id": pd.Series(dtype=object),
                             "price_date": pd.Series(dtype="datetime64[ns, UTC]"),
                             "known_at": pd.Series(dtype="datetime64[ns, UTC]"),
                             "revision_id": pd.Series(dtype=object), "state": pd.Series(dtype=object),
                             "adjusted_close": pd.Series(dtype=float)})
    result = run_asof_fixture(raw_open, raw_close, versions, membership, known, opening,
                              corporate_actions=actions, trade_status=trade_status,
                              trade_status_known_at=trade_known)
    receipt = summarize_asof_run(result)
    assert receipt["status"] == "UNKNOWN"
    assert result.signal_audit["trace_conformance"] == "pass"
    assert result.signal_audit["effective_signal_dates"] == 0
    assert result.signal_audit["signal_conformance"] == "unknown"
    assert result.candidate_orders["order_conformance_given_scores"] == "unknown"
    assert result.benchmark_orders["order_conformance_given_scores"] == "unknown"
    assert result.scores.isna().all().all() and result.candidate.orders.empty


def test_forged_membership_mask_is_rejected_before_signal_calculation(generated_inputs, monkeypatch):
    raw_open, raw_close, _, membership, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    versions = pd.DataFrame({"id": pd.Series(dtype=object),
                             "price_date": pd.Series(dtype="datetime64[ns, UTC]"),
                             "known_at": pd.Series(dtype="datetime64[ns, UTC]"),
                             "revision_id": pd.Series(dtype=object), "state": pd.Series(dtype=object),
                             "adjusted_close": pd.Series(dtype=float)})
    real_membership = runner_module.membership_at_close
    def forged_member_view(member, available):
        view = real_membership(member, available)
        signal = runner_module._frozen_signals(raw_close.index)[1]
        assert bool(view.eligible.at[signal, "A"])
        view.eligible.at[signal, "A"] = False
        view.reason.at[signal, "A"] = "known_nonmember"
        return view
    def must_not_calculate(*args, **kwargs):
        raise AssertionError("signal calculation must not run after a corrupt membership mask")
    monkeypatch.setattr(runner_module, "membership_at_close", forged_member_view)
    monkeypatch.setattr(runner_module, "momentum_252_21_asof", must_not_calculate)
    with pytest.raises(ValueError, match="membership audit mismatch: eligibility"):
        run_asof_fixture(raw_open, raw_close, versions, membership, known, opening,
                         corporate_actions=actions, trade_status=trade_status,
                         trade_status_known_at=trade_known)


def test_later_revision_keeps_historical_account_prefix_and_changes_later_order(integrated):
    result, generated, first, second = integrated
    raw_open, raw_close, _, membership, known, opening, actions, *_ = generated
    trade_status, trade_known = generated[-2:]
    versions = result.input_frames["versions"]
    before_revision = versions[versions.revision_id != "later_correction"].reset_index(drop=True)
    baseline = run_asof_fixture(raw_open, raw_close, before_revision, membership, known, opening,
                                corporate_actions=actions, trade_status=trade_status,
                                trade_status_known_at=trade_known)
    for name in ("candidate", "benchmark"):
        expected, revised = getattr(baseline, name), getattr(result, name)
        # Every mark and position through the second signal's close was made
        # before its next-open orders. Earlier decisions are strictly before it.
        pd.testing.assert_frame_equal(expected.daily.loc[:second], revised.daily.loc[:second])
        pd.testing.assert_frame_equal(expected.positions.loc[:second], revised.positions.loc[:second])
        pd.testing.assert_frame_equal(expected.orders[expected.orders.date <= second].reset_index(drop=True),
                                      revised.orders[revised.orders.date <= second].reset_index(drop=True))
        assert {k: v for k, v in expected.selections.items() if k < second} == {
            k: v for k, v in revised.selections.items() if k < second}
    pd.testing.assert_frame_equal(baseline.asof.scores.loc[:first], result.asof.scores.loc[:first])
    assert baseline.candidate.selections[second] == ("C",)
    assert result.candidate.selections[second] == ("A",)
    execute = raw_close.index[raw_close.index.get_loc(second) + 1]
    assert not baseline.candidate.orders[baseline.candidate.orders.date == execute].reset_index(drop=True).equals(
        result.candidate.orders[result.candidate.orders.date == execute].reset_index(drop=True))
