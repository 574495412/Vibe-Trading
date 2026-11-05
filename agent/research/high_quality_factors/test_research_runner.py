"""End-to-end checks use generated data only, never downloaded market prices."""

from importlib.metadata import PackageNotFoundError, version
from copy import deepcopy
from dataclasses import asdict, replace
import json

import numpy as np
import pandas as pd
import pytest

from research.high_quality_factors.cash_replay import CorporateAction
from research.high_quality_factors.research_runner import (
    _frame_hash, _json_hash, run_research_fixture, safe_run_research_fixture, summarize_research_run,
)
from research.high_quality_factors.strategy_audit import audit_strategy


def _calendar_or_skip():
    xcals = pytest.importorskip("exchange_calendars")
    try:
        if version("exchange_calendars") != "4.13.2":
            pytest.skip("exact pinned XNYS calendar is required")
    except PackageNotFoundError:
        pytest.skip("exact pinned XNYS calendar is required")
    return xcals.get_calendar("XNYS", start="2004-01-01", end="2026-01-02").schedule


@pytest.fixture(scope="module")
def generated_inputs():
    schedule = _calendar_or_skip()
    close_dates = pd.DatetimeIndex(schedule["close"])
    open_times = pd.Series(pd.DatetimeIndex(schedule["open"]), index=close_dates)
    shape = np.arange(len(close_dates), dtype=float)
    prices = pd.DataFrame({name: 100 * np.exp(shape * rate) for name, rate in
                           (("A", .0001), ("B", .0002), ("C", .0003))}, index=close_dates)
    raw = prices.copy()
    membership = pd.DataFrame(True, index=close_dates, columns=prices.columns, dtype="boolean")
    known_at = pd.DataFrame({name: close_dates - pd.Timedelta(minutes=1) for name in prices.columns},
                            index=close_dates)
    january = close_dates[close_dates.tz_convert("America/New_York").date == pd.Timestamp("2005-01-31").date()][0]
    membership.loc[january, "C"] = pd.NA
    split_date = close_dates[close_dates.tz_convert("America/New_York").date == pd.Timestamp("2010-02-01").date()][0]
    split_pos = close_dates.get_loc(split_date)
    raw.loc[split_date:, "C"] /= 2
    action = CorporateAction("C", "split", split_date, close_dates[split_pos - 1], 2.0)
    trade_status = pd.DataFrame("allowed", index=close_dates, columns=prices.columns)
    trade_known_at = pd.DataFrame({name: open_times - pd.Timedelta(minutes=1) for name in prices.columns},
                                  index=close_dates)
    next_day = close_dates[close_dates.get_loc(january) + 1]
    trade_status.loc[next_day, "A"] = "unknown"
    trade_status.loc[next_day, "B"] = "blocked"
    return (raw.copy(), raw.copy(), prices, membership, known_at, open_times, [action],
            january, split_date, trade_status, trade_known_at)


@pytest.fixture(scope="module")
def integrated(generated_inputs):
    raw_open, raw_close, adjusted, member, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    return run_research_fixture(raw_open, raw_close, adjusted, member, known_at, session_opens,
                                corporate_actions=actions, trade_status=trade_status,
                                trade_status_known_at=trade_known_at)


def test_end_to_end_retains_unknown_evidence_and_separate_accounts(integrated, generated_inputs):
    _, _, _, _, _, _, _, january, split_date, *_ = generated_inputs
    assert integrated.evidence_tier == "synthetic_or_unadmitted_research_only"
    assert integrated.evaluation.status == "UNKNOWN"
    assert "point_in_time_security_identity_and_prices" in integrated.unverified_evidence
    assert "mark_price_freshness_and_halt_coverage" in integrated.unverified_evidence
    assert integrated.candidate_arithmetic_audit["arithmetic"] == "pass"
    assert integrated.benchmark_arithmetic_audit["arithmetic"] == "pass"
    assert integrated.candidate_strategy_audit["strategy_conformance"] == "pass"
    assert integrated.benchmark_strategy_audit["strategy_conformance"] == "pass"
    assert integrated.candidate_strategy_audit["signal_dates"] == 252
    assert integrated.benchmark_strategy_audit["signal_dates"] == 252
    assert integrated.candidate_strategy_audit["source_completeness"] == "unknown"
    assert integrated.candidate_arithmetic_audit["source_completeness"] == "unknown"
    assert len(integrated.signal_dates) == 21 * 12
    assert integrated.membership_reasons.at[january, "C"] == "unknown_membership"
    assert integrated.candidate.selections[january] == ("B",)
    assert set(integrated.benchmark.selections[january]) == {"A", "B"}
    next_day = integrated.scores.index[integrated.scores.index.get_loc(january) + 1]
    assert integrated.tradability_reasons.at[next_day, "B"] == "blocked"
    assert integrated.tradability_reasons.at[next_day, "A"] == "status_unknown"
    assert pd.isna(integrated.execution_open.at[next_day, "B"])
    assert not integrated.execution_allowed.at[next_day, "B"]
    candidate_order = integrated.candidate.orders.query("date == @next_day and id == 'B'").iloc[0]
    assert candidate_order.status == "unfilled" and candidate_order.requested_shares > 0
    assert candidate_order.filled_shares == 0 and candidate_order.fee == 0
    benchmark_order = integrated.benchmark.orders.query("date == @next_day and id == 'A'").iloc[0]
    assert benchmark_order.status == "unfilled" and benchmark_order.requested_shares > 0
    assert benchmark_order.filled_shares == 0 and benchmark_order.fee == 0
    assert (integrated.candidate.events["kind"] == "split").any()
    assert integrated.candidate.events.loc[integrated.candidate.events["kind"] == "split", "date"].iloc[0] == split_date
    assert integrated.calendar_receipt["start"] == "2004-01-01"
    assert all(len(value) == 64 for value in integrated.input_sha256.values())
    assert all(len(value) == 64 for value in integrated.code_sha256.values())
    assert "strategy_audit.py" in integrated.code_sha256
    assert "tradability.py" in integrated.code_sha256
    assert "trade_status" in integrated.input_sha256
    assert "trade_status_known_at" in integrated.input_sha256
    assert len(integrated.protocol_sha256) == 64
    assert integrated.runtime_versions["exchange_calendars"] == "4.13.2"
    assert "protocol_pre_registered_and_independently_timestamped" in integrated.unverified_evidence


def test_calendar_gap_fails_before_any_account_is_run(generated_inputs):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    keep = np.ones(len(raw_close), dtype=bool)
    keep[len(keep) // 2] = False
    with pytest.raises(ValueError, match="do not match XNYS"):
        run_research_fixture(raw_open.loc[keep], raw_close.loc[keep], adjusted.loc[keep],
                             membership.loc[keep], known_at.loc[keep], session_opens.loc[keep],
                             corporate_actions=actions, trade_status=trade_status.loc[keep],
                             trade_status_known_at=trade_known_at.loc[keep])


def test_input_fingerprint_changes_for_value_and_label_mutation():
    frame = pd.DataFrame({"A": [1., 2.], "B": [3., 4.]})
    baseline = _frame_hash(frame)
    altered = frame.copy()
    altered.iloc[0, 0] = 1.1
    assert _frame_hash(altered) != baseline
    assert _frame_hash(frame.rename(columns={"A": "C"})) != baseline


def test_frame_fingerprint_preserves_nanoseconds_timezone_and_dtypes():
    t = pd.Timestamp("2024-01-02 16:00:00", tz="America/New_York")
    frame = pd.DataFrame(
        {"known_at": pd.array([t], dtype="datetime64[ns, America/New_York]")},
        index=pd.DatetimeIndex([t]).as_unit("ns"),
    )
    assert frame["known_at"].dtype.unit == "ns" and frame.index.unit == "ns"
    changed_value = frame.copy()
    changed_value.iloc[0, 0] = t + pd.Timedelta(nanoseconds=1)
    assert _frame_hash(changed_value) != _frame_hash(frame)
    changed_index = frame.copy()
    changed_index.index = pd.DatetimeIndex([t + pd.Timedelta(nanoseconds=1)])
    assert _frame_hash(changed_index) != _frame_hash(frame)
    converted = frame.copy()
    converted.index = converted.index.tz_convert("UTC")
    assert _frame_hash(converted) != _frame_hash(frame)
    assert _frame_hash(pd.DataFrame({"x": [1]})) != _frame_hash(pd.DataFrame({"x": [1.0]}))
    assert _frame_hash(pd.DataFrame({1: [1]})) != _frame_hash(pd.DataFrame({"1": [1]}))


def test_json_receipt_round_trip_and_output_hashes(integrated):
    summary = summarize_research_run(integrated)
    assert json.loads(json.dumps(summary, allow_nan=False)) == summary
    assert summary["evaluation"]["status"] == "UNKNOWN"
    assert summary["evaluation"]["numeric_status"] in {"PASS", "FAIL", "UNKNOWN"}
    assert summary["input_sha256_normalized_frames"] == integrated.input_sha256
    assert summary["output_sha256_normalized"] == integrated.output_sha256
    assert summary["candidate_strategy_audit"]["strategy_conformance"] == "pass"
    assert "candidate.strategy_audit" in summary["output_sha256_normalized"]
    assert "account_path_diagnostics.py" in summary["code_file_sha256"]
    for label in ("candidate", "benchmark"):
        diagnostic = summary[f"{label}_path_diagnostics"]
        assert diagnostic["status"] == "DESCRIPTIVE_ONLY"
        assert diagnostic["daily_rows"] == len(integrated.scores)
        assert diagnostic["period"]["status"] == "AVAILABLE"
        assert diagnostic["years"]["2022"]["status"] == "AVAILABLE"
        assert diagnostic["coverage"]["membership"]["signal_dates"] == 252
        assert diagnostic["coverage"]["order_tradability"]["status"] == "AVAILABLE"
        assert diagnostic["orders"]["status"] == "AVAILABLE"
        assert f"{label}.path_diagnostics" in summary["output_sha256_normalized"]
    assert summary["membership_reason_counts_signal_dates"]["unknown_membership"] == 1
    assert summary["tradability_reason_counts_all"]["blocked"] == 1
    assert summary["tradability_reason_counts_on_orders"]["candidate"]["blocked"] == 1
    assert "execution_open" in summary["output_sha256_normalized"]
    assert "tradability_reasons" in summary["output_sha256_normalized"]
    digest = summary.pop("receipt_sha256")
    assert digest == _json_hash(summary)
    corrupted = deepcopy(integrated)
    corrupted.candidate.daily.iloc[-1, corrupted.candidate.daily.columns.get_loc("cash")] += 1
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(corrupted)
    corrupted_audit = deepcopy(integrated)
    corrupted_audit.candidate_strategy_audit["strategy_conformance"] = "altered"
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(corrupted_audit)
    corrupted_reason = deepcopy(integrated)
    corrupted_reason.tradability_reasons.iloc[0, 0] = "altered"
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(corrupted_reason)
    corrupted_path = deepcopy(integrated)
    corrupted_path.candidate_path_diagnostics["daily"][0]["turnover"] += 0.01
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(corrupted_path)
    corrupted_coverage = deepcopy(integrated)
    corrupted_coverage.benchmark_path_diagnostics["coverage"]["membership"]["signal_dates"] += 1
    with pytest.raises(ValueError, match="outputs changed"):
        summarize_research_run(corrupted_coverage)


def test_runner_receipt_preserves_unknown_path_diagnostics(generated_inputs, monkeypatch):
    # Keep actual generated replay frames; simulate a missing reason panel at
    # the diagnostics boundary and ensure the receipt never promotes it.
    import research.high_quality_factors.research_runner as module

    real_describe = module.describe_account_path

    def without_reason_panel(*args, **kwargs):
        kwargs["membership_reasons"] = None
        return real_describe(*args, **kwargs)

    monkeypatch.setattr(module, "describe_account_path", without_reason_panel)
    raw_open, raw_close, adjusted, member, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    run = module.run_research_fixture(raw_open, raw_close, adjusted, member, known_at, session_opens,
                                      corporate_actions=actions, trade_status=trade_status,
                                      trade_status_known_at=trade_known_at)
    summary = module.summarize_research_run(run)
    for label in ("candidate", "benchmark"):
        assert summary[f"{label}_path_diagnostics"]["status"] == "UNKNOWN"
        assert summary[f"{label}_path_diagnostics"]["coverage"]["membership"]["status"] == "UNKNOWN"
    assert summary["evaluation"]["status"] == "UNKNOWN"


def test_explicit_export_roundtrip_and_mutation_rejection(integrated, tmp_path):
    from research.high_quality_factors.account_export import export_research_run, verify_research_export

    bad = deepcopy(integrated)
    bad.candidate.daily.iloc[-1, bad.candidate.daily.columns.get_loc("cash")] += 1
    rejected = tmp_path / "mutated-run"
    with pytest.raises(ValueError, match="outputs changed"):
        export_research_run(bad, rejected)
    assert not rejected.exists()

    existing = tmp_path / "already-exists"
    existing.mkdir()
    marker = existing / "user-file.txt"
    marker.write_text("preserve me")
    with pytest.raises(ValueError, match="already exists"):
        export_research_run(integrated, existing)
    assert marker.read_text() == "preserve me"

    destination = tmp_path / "research-output"
    manifest = export_research_run(integrated, destination)
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_EXPORT_NOT_ADMITTED"
    assert verify_research_export(destination)["status"] == "VERIFIED_LOCAL_BYTES_ONLY"
    receipt = json.loads((destination / "research_receipt.json").read_text())
    assert receipt["evaluation"]["status"] == "UNKNOWN"
    assert not any("price" in item.name for item in destination.iterdir())
    file = destination / "candidate_daily.parquet"
    file.write_bytes(file.read_bytes() + b"corruption")
    with pytest.raises(ValueError, match="bytes differ"):
        verify_research_export(destination)


def test_export_rejects_incomplete_bundle(tmp_path):
    from research.high_quality_factors.account_export import verify_research_export

    with pytest.raises(ValueError, match="completion manifest"):
        verify_research_export(tmp_path)


def test_export_interruption_never_writes_completion_manifest(integrated, tmp_path, monkeypatch):
    import research.high_quality_factors.account_export as module

    actual_write = module._write_json

    def interrupt_at_receipt(path, value):
        if path.name == "research_receipt.json":
            raise OSError("simulated interrupted write")
        return actual_write(path, value)

    monkeypatch.setattr(module, "_write_json", interrupt_at_receipt)
    destination = tmp_path / "interrupted"
    with pytest.raises(OSError, match="simulated interrupted"):
        module.export_research_run(integrated, destination)
    assert destination.is_dir()
    assert not (destination / "manifest.json").exists()
    with pytest.raises(ValueError, match="completion manifest"):
        module.verify_research_export(destination)


@pytest.mark.parametrize("change", ["missing_order", "wrong_selection"])
def test_full_runner_output_reconstruction_rejects_corruption(integrated, generated_inputs, change):
    raw_open, raw_close, adjusted, membership, known_at, _, actions, *_ = generated_inputs
    account = deepcopy(integrated.candidate)
    if change == "missing_order":
        account.orders = account.orders.iloc[1:].copy()
        message = "missing, extra or mistimed order"
    else:
        date = next(day for day, chosen in account.selections.items() if chosen is not None)
        account.selections[date] = ("not-the-selected-security",)
        message = "selection"
    fields = ["effective_date", "id", "kind", "value", "known_at", "pay_date",
              "pay_available_at", "currency"]
    source_actions = pd.DataFrame([asdict(action) for action in actions], columns=fields)
    with pytest.raises(ValueError, match=message):
        audit_strategy(adjusted, integrated.execution_open, raw_close, membership, known_at, integrated.scores,
                       account.daily, account.positions, account.orders, account.selections,
                       account.events, source_actions)


@pytest.mark.parametrize("field", ["input_sha256", "code_sha256", "runtime_versions", "calendar_receipt"])
def test_receipt_detects_mutable_metadata_changes(integrated, field):
    corrupted = deepcopy(integrated)
    mapping = getattr(corrupted, field)
    key = next(iter(mapping))
    mapping[key] = "altered"
    with pytest.raises(ValueError, match="metadata changed"):
        summarize_research_run(corrupted)


def test_receipt_detects_replaced_protocol_or_evidence_state(integrated):
    for corrupted in (replace(integrated, protocol_sha256="0" * 64),
                      replace(integrated, unverified_evidence=()),
                      replace(integrated, evidence_tier="unjustified")):
        with pytest.raises(ValueError, match="metadata changed"):
            summarize_research_run(corrupted)


def test_action_coverage_must_be_an_explicit_list(generated_inputs):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, *_ = generated_inputs
    with pytest.raises(ValueError, match="explicit list"):
        run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, session_opens,
                             corporate_actions=None)


def test_trade_status_panels_are_required_and_alignment_is_fail_closed(generated_inputs):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    with pytest.raises(ValueError, match="explicit trade_status"):
        run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, session_opens,
                             corporate_actions=actions)
    with pytest.raises(ValueError, match="exactly aligned"):
        run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, session_opens,
                             corporate_actions=actions, trade_status=trade_status.iloc[::-1],
                             trade_status_known_at=trade_known_at)
    receipt = safe_run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, session_opens,
                                        corporate_actions=actions)
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "failed"
    assert receipt["input_sha256_normalized_frames_observed_after_failure"]["trade_status"] is None


def test_safe_runner_records_missing_inputs_as_unknown():
    receipt = safe_run_research_fixture(None, None, None, None, None, None, corporate_actions=None)
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "failed"
    assert receipt["failure"]["kind"] == "ValueError"
    assert receipt["input_sha256_normalized_frames_observed_after_failure"]["raw_close"] is None
    assert len(receipt["protocol_file_sha256_observed_after_failure"]) == 64
    assert json.loads(json.dumps(receipt, allow_nan=False)) == receipt
    digest = receipt.pop("receipt_sha256")
    assert digest == _json_hash(receipt)


def test_safe_runner_records_calendar_gap_as_unknown(generated_inputs):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    keep = np.ones(len(raw_close), dtype=bool)
    keep[len(keep) // 2] = False
    receipt = safe_run_research_fixture(raw_open.loc[keep], raw_close.loc[keep], adjusted.loc[keep],
                                        membership.loc[keep], known_at.loc[keep], session_opens.loc[keep],
                                        corporate_actions=actions, trade_status=trade_status.loc[keep],
                                        trade_status_known_at=trade_known_at.loc[keep])
    assert receipt["status"] == "UNKNOWN" and receipt["outcome"] == "failed"
    assert receipt["failure"]["kind"] == "ValueError"
    assert "do not match XNYS" in receipt["failure"]["message"]
    assert all(len(x) == 64 for x in receipt["input_sha256_normalized_frames_observed_after_failure"].values())


def test_safe_runner_returns_completed_synthetic_receipt(generated_inputs, integrated):
    raw_open, raw_close, adjusted, membership, known_at, session_opens, actions, *_ = generated_inputs
    trade_status, trade_known_at = generated_inputs[-2:]
    result = safe_run_research_fixture(raw_open, raw_close, adjusted, membership, known_at, session_opens,
                                       corporate_actions=actions, trade_status=trade_status,
                                       trade_status_known_at=trade_known_at)
    assert result["status"] == "UNKNOWN" and result["outcome"] == "completed_unadmitted"
    assert result["research_receipt"]["output_sha256_normalized"] == integrated.output_sha256
    assert result["research_receipt"]["evaluation"]["status"] == "UNKNOWN"
    assert json.loads(json.dumps(result, allow_nan=False)) == result
