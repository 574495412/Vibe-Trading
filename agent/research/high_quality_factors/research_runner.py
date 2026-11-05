"""Connect the frozen factor and account components for offline research.

This integration can exercise synthetic fixtures and unadmitted data. It does
not verify input licensing, security identity, historical point-in-time
availability, event completeness, realistic fills or independent review of
the strategy reconstruction. Consequently this implementation has no route to economic
promotion: the OOS decision remains UNKNOWN. A future verified data adapter
and independent conformance audit must supply actual, inspectable evidence;
caller-supplied booleans, paths and hashes are not those checks.
The recorded file hashes identify bytes read from disk before and after the
run; they do not independently prove that already-imported Python code was
loaded from those exact bytes. A future production-quality receipt must bind
an isolated fresh process and its dependencies to the preserved artifacts.

No network, broker, registry or existing project code is touched here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import struct
import sys
from typing import Any

import numpy as np
import pandas as pd

from research.high_quality_factors.account_path_diagnostics import describe_account_path
from research.high_quality_factors.calendar_check import check_xnys_calendar
from research.high_quality_factors.cash_replay import INITIAL_CASH, CorporateAction, Replay, replay_cash_account
from research.high_quality_factors.evaluation import Evaluation, evaluate_oos
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.momentum import momentum_252_21
from research.high_quality_factors.strategy_audit import audit_strategy
from research.high_quality_factors.tradability import opens_as_known_at_session


REQUIRED_UNVERIFIED = (
    "licensed_complete_data",
    "point_in_time_security_identity_and_prices",
    "complete_corporate_actions_and_delistings",
    "execution_liquidity_and_fill_realism",
    "mark_price_freshness_and_halt_coverage",
    "independent_strategy_and_order_reconstruction",
    "runtime_execution_bound_to_source_bytes",
    "protocol_pre_registered_and_independently_timestamped",
)


@dataclass(frozen=True)
class ResearchRun:
    """In-memory research output; no PASS/FAIL or production endorsement."""

    candidate: Replay
    benchmark: Replay
    scores: pd.DataFrame
    membership_reasons: pd.DataFrame
    execution_open: pd.DataFrame
    execution_allowed: pd.DataFrame
    tradability_reasons: pd.DataFrame
    signal_dates: tuple[pd.Timestamp, ...]
    calendar_receipt: dict[str, str | int]
    candidate_arithmetic_audit: dict[str, Any]
    benchmark_arithmetic_audit: dict[str, Any]
    candidate_strategy_audit: dict[str, Any]
    benchmark_strategy_audit: dict[str, Any]
    candidate_path_diagnostics: dict[str, Any]
    benchmark_path_diagnostics: dict[str, Any]
    evaluation: Evaluation
    input_sha256: dict[str, str]
    code_sha256: dict[str, str]
    protocol_sha256: str
    runtime_versions: dict[str, str]
    output_sha256: dict[str, str]
    evidence_tier: str
    unverified_evidence: tuple[str, ...]
    metadata_sha256: str


def _encoded_scalar(value: Any) -> bytes:
    """Type-tag one supported scalar, preserving timestamps to nanoseconds."""
    if value is None or value is pd.NA or value is pd.NaT:
        return b"N"
    if isinstance(value, (str, np.str_)):
        return b"S" + str(value).encode("utf-8")
    if isinstance(value, (bytes, np.bytes_)):
        return b"Y" + bytes(value)
    if isinstance(value, (pd.Timestamp, datetime, np.datetime64)):
        timestamp = pd.Timestamp(value)
        if pd.isna(timestamp):
            return b"N"
        zone = str(timestamp.tz) if timestamp.tz is not None else "naive"
        return b"T" + str(timestamp.value).encode("ascii") + b"|" + zone.encode("utf-8")
    if isinstance(value, date):
        return b"D" + value.isoformat().encode("ascii")
    if isinstance(value, (bool, np.bool_)):
        return b"B1" if value else b"B0"
    if isinstance(value, (int, np.integer)):
        return b"I" + str(int(value)).encode("ascii")
    if isinstance(value, (float, np.floating)):
        if isinstance(value, np.floating) and value.dtype.itemsize > 8:
            raise ValueError("extended-precision floating values are unsupported for frame fingerprinting")
        number = float(value)
        return b"N" if np.isnan(number) else b"F" + struct.pack(">d", number)
    raise ValueError(f"unsupported value type for frame fingerprint: {type(value).__name__}")


def _frame_hash(frame: pd.DataFrame | pd.Series) -> str:
    """Hash a typed normalized frame, not its original source file bytes.

    Index/column labels, their structural types, dtypes, timestamp zones and
    nanosecond values are included. Missing values are intentionally
    normalized. Producer versions are reported separately; a file receipt
    must hash the original artifact independently.
    """
    if isinstance(frame, pd.Series):
        frame = frame.to_frame()
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("fingerprinted input must be a DataFrame or Series")
    if isinstance(frame.index, pd.MultiIndex) or isinstance(frame.columns, pd.MultiIndex):
        raise ValueError("multi-level labels are unsupported for frame fingerprinting")
    digest = sha256()
    def add(payload: bytes) -> None:
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    add(b"vibe-normalized-frame-v2")
    add(type(frame.index).__name__.encode("utf-8"))
    add(str(frame.index.dtype).encode("utf-8"))
    add(_encoded_scalar(frame.index.name))
    add(type(frame.columns).__name__.encode("utf-8"))
    add(str(frame.columns.dtype).encode("utf-8"))
    add(_encoded_scalar(frame.columns.name))
    add(str(len(frame.index)).encode("ascii"))
    add(str(len(frame.columns)).encode("ascii"))
    for label in frame.index:
        add(_encoded_scalar(label))
    for name, series in frame.items():
        add(_encoded_scalar(name))
        add(str(series.dtype).encode("utf-8"))
        for value in series.array:
            add(_encoded_scalar(value))
    return digest.hexdigest()


def _inputs_hash(frames: dict[str, pd.DataFrame | pd.Series], actions: list[CorporateAction]) -> dict[str, str]:
    result = {name: _frame_hash(frame) for name, frame in sorted(frames.items())}
    try:
        action_values = [asdict(action) for action in actions]
    except TypeError as exc:
        raise ValueError("every corporate action must be a CorporateAction") from exc
    payload = json.dumps(action_values, sort_keys=True, separators=(",", ":"), default=str)
    result["corporate_actions"] = sha256(payload.encode("utf-8")).hexdigest()
    return result


def _code_hash() -> dict[str, str]:
    directory = Path(__file__).resolve().parent
    names = ("research_runner.py", "account_path_diagnostics.py", "calendar_check.py", "cash_replay.py", "evaluation.py",
             "ledger_audit.py", "membership.py", "momentum.py", "price_types.py", "strategy_audit.py", "tradability.py")
    return {name: sha256((directory / name).read_bytes()).hexdigest() for name in names}


def _protocol_hash() -> str:
    return sha256((Path(__file__).resolve().parent / "README.md").read_bytes()).hexdigest()


def _json_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def _output_hashes(candidate: Replay, benchmark: Replay, scores: pd.DataFrame,
                   reasons: pd.DataFrame, execution_open: pd.DataFrame,
                   execution_allowed: pd.DataFrame, tradability_reasons: pd.DataFrame,
                   signal_dates: tuple[pd.Timestamp, ...],
                   candidate_audit: dict[str, Any], benchmark_audit: dict[str, Any],
                   candidate_strategy: dict[str, Any], benchmark_strategy: dict[str, Any],
                   candidate_diagnostics: dict[str, Any], benchmark_diagnostics: dict[str, Any],
                   evaluation: Evaluation) -> dict[str, str]:
    result = {"scores": _frame_hash(scores), "membership_reasons": _frame_hash(reasons),
              "execution_open": _frame_hash(execution_open),
              "execution_allowed": _frame_hash(execution_allowed),
              "tradability_reasons": _frame_hash(tradability_reasons)}
    for label, account in (("candidate", candidate), ("benchmark", benchmark)):
        for name in ("daily", "positions", "orders", "events", "stock_receivables"):
            result[f"{label}.{name}"] = _frame_hash(getattr(account, name))
        selections = [{"date": pd.Timestamp(date).isoformat(),
                       "ids": list(selected) if selected is not None else None}
                      for date, selected in sorted(account.selections.items())]
        result[f"{label}.selections"] = _json_hash(selections)
    result["signal_dates"] = _json_hash([pd.Timestamp(date).isoformat() for date in signal_dates])
    result["candidate.arithmetic_audit"] = _json_hash(candidate_audit)
    result["benchmark.arithmetic_audit"] = _json_hash(benchmark_audit)
    result["candidate.strategy_audit"] = _json_hash(candidate_strategy)
    result["benchmark.strategy_audit"] = _json_hash(benchmark_strategy)
    result["candidate.path_diagnostics"] = _json_hash(candidate_diagnostics)
    result["benchmark.path_diagnostics"] = _json_hash(benchmark_diagnostics)
    result["evaluation"] = _json_hash(asdict(evaluation))
    return result


def _metadata_hash(input_sha256: dict[str, str], code_sha256: dict[str, str],
                   protocol_sha256: str, runtime_versions: dict[str, str],
                   calendar_receipt: dict[str, str | int], output_sha256: dict[str, str],
                   evidence_tier: str, unverified_evidence: tuple[str, ...]) -> str:
    return _json_hash({"input_sha256": input_sha256, "code_sha256": code_sha256,
                       "protocol_sha256": protocol_sha256, "runtime_versions": runtime_versions,
                       "calendar_receipt": calendar_receipt, "output_sha256": output_sha256,
                       "evidence_tier": evidence_tier, "unverified_evidence": unverified_evidence})


def summarize_research_run(run: ResearchRun) -> dict[str, Any]:
    """Return a JSON-safe receipt; it is not independently validated evidence.

    Hashes identify normalized in-memory outputs, not original source-file
    bytes or cryptographic signatures. They detect output mutation after this
    run but cannot prove pre-registration, provenance or an authentic receipt.
    The caller chooses whether and where to persist this result.
    """
    if not isinstance(run, ResearchRun):
        raise ValueError("run must be a ResearchRun")
    if _metadata_hash(run.input_sha256, run.code_sha256, run.protocol_sha256,
                      run.runtime_versions, run.calendar_receipt, run.output_sha256,
                      run.evidence_tier, run.unverified_evidence) != run.metadata_sha256:
        raise ValueError("research metadata changed since the run")
    current = _output_hashes(run.candidate, run.benchmark, run.scores,
                             run.membership_reasons, run.execution_open, run.execution_allowed,
                             run.tradability_reasons, run.signal_dates,
                             run.candidate_arithmetic_audit, run.benchmark_arithmetic_audit,
                             run.candidate_strategy_audit, run.benchmark_strategy_audit,
                             run.candidate_path_diagnostics, run.benchmark_path_diagnostics,
                             run.evaluation)
    if current != run.output_sha256:
        raise ValueError("research outputs changed since the run")
    def path_summary(diagnostics):
        # Daily details remain in ResearchRun and are bound by output_sha256.
        return {key: value for key, value in diagnostics.items() if key != "daily"} | {
            "daily_rows": len(diagnostics.get("daily", []))
        }

    body = {
        "receipt_type": "synthetic_or_unadmitted_research_not_independent_evidence",
        "evidence_tier": run.evidence_tier,
        "unverified_evidence": list(run.unverified_evidence),
        "input_sha256_normalized_frames": run.input_sha256,
        "code_file_sha256": run.code_sha256,
        "protocol_file_sha256": run.protocol_sha256,
        "fingerprint_limitations": (
            "Hashes do not establish source-file bytes, provenance, pre-registration, "
            "runtime-to-source equivalence, or independently verified performance."
        ),
        "runtime_versions": run.runtime_versions,
        "calendar_receipt": run.calendar_receipt,
        "candidate_arithmetic_audit": run.candidate_arithmetic_audit,
        "benchmark_arithmetic_audit": run.benchmark_arithmetic_audit,
        "candidate_strategy_audit": run.candidate_strategy_audit,
        "benchmark_strategy_audit": run.benchmark_strategy_audit,
        "candidate_path_diagnostics": path_summary(run.candidate_path_diagnostics),
        "benchmark_path_diagnostics": path_summary(run.benchmark_path_diagnostics),
        "membership_reason_counts_all": {
            str(reason): int(count) for reason, count in
            run.membership_reasons.stack().value_counts().items()
        },
        "membership_reason_counts_signal_dates": {
            str(reason): int(count) for reason, count in
            run.membership_reasons.loc[list(run.signal_dates)].stack().value_counts().items()
        },
        "tradability_reason_counts_all": {
            str(reason): int(count) for reason, count in
            run.tradability_reasons.stack().value_counts().items()
        },
        "tradability_reason_counts_on_orders": {
            name: {str(reason): int(count) for reason, count in pd.Series(
                [run.tradability_reasons.at[row.date, row.id]
                 for row in account.orders.itertuples(index=False)], dtype="object"
            ).value_counts().items()}
            for name, account in (("candidate", run.candidate), ("benchmark", run.benchmark))
        },
        "evaluation": asdict(run.evaluation),
        "output_sha256_normalized": run.output_sha256,
        "metadata_sha256": run.metadata_sha256,
    }
    # Round-trip enforces JSON-compatible primitives and canonicalizes year keys.
    result = json.loads(json.dumps(body, sort_keys=True, allow_nan=False))
    result["receipt_sha256"] = _json_hash(result)
    return result


def _frozen_signals(calendar: pd.DatetimeIndex) -> tuple[pd.Timestamp, ...]:
    """Last session of every month from January 2005 to December 2025."""
    local = calendar.tz_convert("America/New_York")
    signals = tuple(calendar[i] for i in range(len(calendar) - 1)
                    if 2005 <= local[i].year <= 2025
                    and (local[i].year, local[i].month) != (local[i + 1].year, local[i + 1].month))
    months = [(x.tz_convert("America/New_York").year, x.tz_convert("America/New_York").month)
              for x in signals]
    expected = [(year, month) for year in range(2005, 2026) for month in range(1, 13)]
    if months != expected:
        raise ValueError("complete 2005-2025 month-end signal calendar is required")
    return signals


def run_research_fixture(
    raw_open: pd.DataFrame,
    raw_close: pd.DataFrame,
    adjusted_close: pd.DataFrame,
    membership: pd.DataFrame,
    membership_known_at: pd.DataFrame,
    session_open_at: pd.Series,
    *,
    corporate_actions: list[CorporateAction],
    trade_status: pd.DataFrame | None = None,
    trade_status_known_at: pd.DataFrame | None = None,
) -> ResearchRun:
    """Run the fixed contract on a synthetic fixture or unadmitted data.

    Inputs must be exactly aligned to all XNYS actual session closes from
    2004-01-01 through 2026-01-02. The extra session permits the December 2025
    signal's next-open order without changing the OOS ending on 2025-12-31.
    The caller supplies an explicit action list; its completeness cannot be
    established here. The list is used only by the limited action simulator,
    which rejects unsupported/ambiguous actions. Unknown membership is excluded
    with a retained reason and is not interpreted as a confirmed nonmember.
    Opening execution requires separately supplied status and availability
    panels; unknown, late or blocked status masks only that session's fill
    price. It never changes prior-close scores, selections or target orders.
    Closing marks remain separate inputs: opening status does not prove a
    full-day halt or a fresh close. The inputs do not themselves prove that
    status, prices, or fills are real.

    The independent ledger checker verifies arithmetic. A separate strategy
    checker reconstructs expected scores, selections and orders from the
    supplied inputs; neither establishes source/event completeness or an
    independently verified runtime. The final numerical
    evaluator is deliberately given unverified evidence for PIT, the account,
    and independent audit. Its synthetic/unadmitted outputs MUST NOT be
    represented as verified performance, or as passing a live/paper gate.
    """
    if not isinstance(corporate_actions, list) or not all(isinstance(x, CorporateAction) for x in corporate_actions):
        raise ValueError("corporate_actions must be an explicit list of CorporateAction records")
    if not isinstance(raw_close, pd.DataFrame) or not isinstance(raw_close.index, pd.DatetimeIndex):
        raise ValueError("raw_close must be a DataFrame on the session-close calendar")
    calendar = raw_close.index
    if calendar.tz is None:
        raise ValueError("session closes must be timezone-aware")
    if not isinstance(session_open_at, pd.Series) or not session_open_at.index.equals(calendar):
        raise ValueError("session opens must align with the close calendar")
    if not isinstance(trade_status, pd.DataFrame) or not isinstance(trade_status_known_at, pd.DataFrame):
        raise ValueError("explicit trade_status and trade_status_known_at panels are required")
    frames = {"raw_open": raw_open, "raw_close": raw_close,
              "adjusted_close": adjusted_close, "membership": membership,
              "membership_known_at": membership_known_at, "session_open_at": session_open_at,
              "trade_status": trade_status, "trade_status_known_at": trade_status_known_at}
    inputs_before = _inputs_hash(frames, corporate_actions)
    code_before = _code_hash()
    protocol_before = _protocol_hash()
    calendar_receipt = check_xnys_calendar(calendar, session_open_at,
                                           start="2004-01-01", end="2026-01-02")
    signal_dates = _frozen_signals(calendar)
    view = membership_at_close(membership, membership_known_at)
    scores = momentum_252_21(adjusted_close, eligible=view.eligible)
    execution = opens_as_known_at_session(raw_open, trade_status, trade_status_known_at, session_open_at)
    close_times = pd.Series(calendar, index=calendar)

    def replay(benchmark: bool) -> Replay:
        return replay_cash_account(
            execution.masked_open, raw_close, scores, view.eligible, list(signal_dates),
            corporate_actions=corporate_actions, confirmed_complete_corporate_actions=True,
            session_open_at=session_open_at, session_close_at=close_times,
            benchmark=benchmark,
        )

    candidate, benchmark = replay(False), replay(True)

    def reconstruct(result: Replay) -> dict[str, Any]:
        return audit_ledger(result.daily, result.positions, result.orders, result.events,
                            execution.masked_open, raw_close, session_open_at, close_times,
                            result.stock_receivables)

    candidate_audit, benchmark_audit = reconstruct(candidate), reconstruct(benchmark)
    action_columns = ["effective_date", "id", "kind", "value", "known_at", "pay_date",
                      "pay_available_at", "currency", "successor_id", "stock_ratio", "stock_available_at",
                      "entitlement_policy"]
    action_table = pd.DataFrame([asdict(action) for action in corporate_actions], columns=action_columns)

    def reconstruct_strategy(result: Replay, *, is_benchmark: bool) -> dict[str, Any]:
        return audit_strategy(adjusted_close, execution.masked_open, raw_close, membership, membership_known_at,
                              scores, result.daily, result.positions, result.orders, result.selections,
                              result.events, action_table, benchmark=is_benchmark,
                              stock_receivables=result.stock_receivables)

    candidate_strategy = reconstruct_strategy(candidate, is_benchmark=False)
    benchmark_strategy = reconstruct_strategy(benchmark, is_benchmark=True)
    for strategy_result in (candidate_strategy, benchmark_strategy):
        if strategy_result["signal_dates"] != len(signal_dates):
            raise RuntimeError("strategy audit did not cover every frozen signal date")

    def describe(result: Replay) -> dict[str, Any]:
        return describe_account_path(result.daily, result.positions, raw_close,
                                     result.orders, result.stock_receivables,
                                     initial_nav=INITIAL_CASH,
                                     membership_reasons=view.reason,
                                     tradability_reasons=execution.reason,
                                     signal_dates=signal_dates)

    candidate_path = describe(candidate)
    benchmark_path = describe(benchmark)
    evaluation = evaluate_oos(
        candidate.daily, candidate.orders, benchmark.daily, benchmark.orders,
        expected_calendar=calendar, session_opens=session_open_at,
        evidence={"pit": None, "calendar": None, "ledger": None, "independent_audit": None},
    )
    if evaluation.status != "UNKNOWN":
        raise RuntimeError("unadmitted data must never receive an economic PASS or FAIL")
    if (_inputs_hash(frames, corporate_actions) != inputs_before or _code_hash() != code_before
            or _protocol_hash() != protocol_before):
        raise RuntimeError("input or research source bytes changed during the run")
    output_hashes = _output_hashes(candidate, benchmark, scores, view.reason, execution.masked_open,
                                   execution.can_execute, execution.reason, signal_dates,
                                   candidate_audit, benchmark_audit, candidate_strategy,
                                   benchmark_strategy, candidate_path, benchmark_path, evaluation)
    runtime = {"python": sys.version.split()[0], "numpy": np.__version__,
               "pandas": pd.__version__,
               "exchange_calendars": str(calendar_receipt["reference_version"])}
    tier = "synthetic_or_unadmitted_research_only"
    metadata_hash = _metadata_hash(inputs_before, code_before, protocol_before, runtime,
                                   calendar_receipt, output_hashes, tier, REQUIRED_UNVERIFIED)
    return ResearchRun(
        candidate=candidate, benchmark=benchmark, scores=scores,
        membership_reasons=view.reason, execution_open=execution.masked_open,
        execution_allowed=execution.can_execute, tradability_reasons=execution.reason,
        signal_dates=signal_dates,
        calendar_receipt=calendar_receipt, candidate_arithmetic_audit=candidate_audit,
        benchmark_arithmetic_audit=benchmark_audit, candidate_strategy_audit=candidate_strategy,
        benchmark_strategy_audit=benchmark_strategy,
        candidate_path_diagnostics=candidate_path, benchmark_path_diagnostics=benchmark_path,
        evaluation=evaluation,
        input_sha256=inputs_before, code_sha256=code_before, protocol_sha256=protocol_before,
        runtime_versions=runtime,
        output_sha256=output_hashes,
        evidence_tier=tier,
        unverified_evidence=REQUIRED_UNVERIFIED,
        metadata_sha256=metadata_hash,
    )


def safe_run_research_fixture(
    raw_open: pd.DataFrame | None,
    raw_close: pd.DataFrame | None,
    adjusted_close: pd.DataFrame | None,
    membership: pd.DataFrame | None,
    membership_known_at: pd.DataFrame | None,
    session_open_at: pd.Series | None,
    *,
    corporate_actions: list[CorporateAction] | None,
    trade_status: pd.DataFrame | None = None,
    trade_status_known_at: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Return a JSON-safe UNKNOWN receipt for completed or failed research.

    This wrapper never writes files or turns a failure into a PASS. On an
    exception it records the exception type, a bounded diagnostic message and
    fingerprints that can be computed from the *post-failure* inputs; those
    fingerprints do not prove what an earlier calculation consumed. Errors
    from the successful-path receipt are handled in the same way. Keyboard
    interrupts and process termination are not intercepted.
    """
    try:
        run = run_research_fixture(raw_open, raw_close, adjusted_close, membership,
                                   membership_known_at, session_open_at,
                                   corporate_actions=corporate_actions, trade_status=trade_status,
                                   trade_status_known_at=trade_status_known_at)
        result = {"status": "UNKNOWN", "outcome": "completed_unadmitted",
                  "research_receipt": summarize_research_run(run)}
    except Exception as exc:  # noqa: BLE001 - failed data must yield an UNKNOWN receipt
        frames = {"raw_open": raw_open, "raw_close": raw_close,
                  "adjusted_close": adjusted_close, "membership": membership,
                  "membership_known_at": membership_known_at, "session_open_at": session_open_at,
                  "trade_status": trade_status, "trade_status_known_at": trade_status_known_at}
        fingerprints: dict[str, str | None] = {}
        unavailable: dict[str, str] = {}
        for name, frame in frames.items():
            try:
                fingerprints[name] = _frame_hash(frame)
            except Exception as hash_exc:  # noqa: BLE001 - retain the other independent fingerprints
                fingerprints[name] = None
                unavailable[name] = type(hash_exc).__name__
        try:
            if not isinstance(corporate_actions, list) or not all(isinstance(x, CorporateAction) for x in corporate_actions):
                raise ValueError("actions unavailable")
            fingerprints["corporate_actions"] = _inputs_hash({}, corporate_actions)["corporate_actions"]
        except Exception as hash_exc:  # noqa: BLE001
            fingerprints["corporate_actions"] = None
            unavailable["corporate_actions"] = type(hash_exc).__name__
        try:
            code_hashes = _code_hash()
        except Exception as hash_exc:  # noqa: BLE001
            code_hashes = None
            unavailable["code"] = type(hash_exc).__name__
        try:
            protocol_hash = _protocol_hash()
        except Exception as hash_exc:  # noqa: BLE001
            protocol_hash = None
            unavailable["protocol"] = type(hash_exc).__name__
        try:
            calendar_version = version("exchange_calendars")
        except PackageNotFoundError:
            calendar_version = "unavailable"
        result = {
            "status": "UNKNOWN", "outcome": "failed",
            "failure": {"kind": type(exc).__name__, "message": str(exc)[:500]},
            "evidence_tier": "synthetic_or_unadmitted_research_only",
            "unverified_evidence": list(REQUIRED_UNVERIFIED),
            "input_sha256_normalized_frames_observed_after_failure": fingerprints,
            "fingerprints_unavailable": unavailable,
            "code_file_sha256_observed_after_failure": code_hashes,
            "protocol_file_sha256_observed_after_failure": protocol_hash,
            "runtime_versions": {"python": sys.version.split()[0], "numpy": np.__version__,
                                 "pandas": pd.__version__, "exchange_calendars": calendar_version},
            "limitations": "Failure fingerprints describe later observations, not verified source files or executed bytes.",
        }
    result = json.loads(json.dumps(result, sort_keys=True, allow_nan=False))
    result["receipt_sha256"] = _json_hash(result)
    return result
