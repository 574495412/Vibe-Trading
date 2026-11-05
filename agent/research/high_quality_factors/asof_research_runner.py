"""Synthetic/unadmitted version-aware account fixture; never an admission gate.

This connects version-time factor calculation, independent signal conformance,
the existing account replay and conditional order/ledger audits. Input hashes
identify normalized in-memory objects, not original vendor bytes, legally
usable data, complete versions, authentic publication times, or a coherent
adjustment vintage. Caller declarations of synthetic origin are unauthenticated.
"""

from dataclasses import asdict, dataclass, fields
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from research.high_quality_factors.account_path_diagnostics import describe_account_path
from research.high_quality_factors.asof_membership_audit import audit_asof_membership
from research.high_quality_factors.asof_momentum import AsOfMomentum, momentum_252_21_asof
from research.high_quality_factors.asof_signal_audit import audit_asof_signals
from research.high_quality_factors.calendar_check import check_xnys_calendar
from research.high_quality_factors.cash_replay import INITIAL_CASH, CorporateAction, Replay, replay_cash_account
from research.high_quality_factors.evaluation import Evaluation, evaluate_oos
from research.high_quality_factors.ledger_audit import audit_ledger
from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.research_runner import (
    REQUIRED_UNVERIFIED, _code_hash, _frame_hash, _frozen_signals, _inputs_hash, _json_hash, _output_hashes,
)
from research.high_quality_factors.strategy_audit import audit_orders_from_scores
from research.high_quality_factors.tradability import opens_as_known_at_session


@dataclass
class AsOfResearchRun:
    """Inspectable unadmitted results; every output and input can be rehashed."""

    candidate: Replay
    benchmark: Replay
    asof: AsOfMomentum
    scores: pd.DataFrame
    membership_reasons: pd.DataFrame
    execution_open: pd.DataFrame
    execution_allowed: pd.DataFrame
    tradability_reasons: pd.DataFrame
    signal_dates: tuple[pd.Timestamp, ...]
    membership_audit: dict
    signal_audit: dict
    candidate_ledger: dict
    benchmark_ledger: dict
    candidate_orders: dict
    benchmark_orders: dict
    candidate_path: dict
    benchmark_path: dict
    evaluation: Evaluation
    calendar_receipt: dict
    input_frames: dict
    actions: list
    input_sha256: dict
    code_sha256: dict
    protocol_sha256: dict
    runtime: dict
    output_sha256: dict
    metadata_sha256: str


def _code_hashes():
    directory = Path(__file__).resolve().parent
    result = _code_hash()
    for name in ("asof_membership_audit.py", "asof_momentum.py", "asof_signal_audit.py", "asof_research_runner.py"):
        result[name] = sha256((directory / name).read_bytes()).hexdigest()
    return result


def _protocol_hashes():
    directory = Path(__file__).resolve().parent
    return {name: sha256((directory / name).read_bytes()).hexdigest()
            for name in ("README.md", "ASOF_MOMENTUM.md", "ASOF_RESEARCH_RUNNER.md")}


def _outputs(run):
    hashes = _output_hashes(run.candidate, run.benchmark, run.scores, run.membership_reasons,
                            run.execution_open, run.execution_allowed, run.tradability_reasons,
                            run.signal_dates, run.candidate_ledger, run.benchmark_ledger,
                            run.candidate_orders, run.benchmark_orders, run.candidate_path,
                            run.benchmark_path, run.evaluation)
    hashes.update({"asof.scores": _frame_hash(run.asof.scores),
                   "asof.reasons": _frame_hash(run.asof.reasons),
                   "asof.observations": _frame_hash(run.asof.observations),
                   "asof.membership_audit": _json_hash(run.membership_audit),
                   "asof.signal_audit": _json_hash(run.signal_audit)})
    return hashes


def _metadata(run):
    return {"status": "UNKNOWN", "evidence_tier": "synthetic_or_unadmitted_research_only",
            "input_sha256": run.input_sha256, "code_sha256": run.code_sha256,
            "protocol_sha256": run.protocol_sha256, "runtime": run.runtime,
            "calendar_receipt": run.calendar_receipt, "output_sha256": run.output_sha256,
            "unverified_evidence": list(REQUIRED_UNVERIFIED)}


def summarize_asof_run(run: AsOfResearchRun) -> dict:
    """Recheck normalized objects and files before producing an UNKNOWN receipt."""
    if not isinstance(run, AsOfResearchRun):
        raise ValueError("expected AsOfResearchRun")
    if _inputs_hash(run.input_frames, run.actions) != run.input_sha256:
        raise ValueError("as-of input changed since the run")
    if _code_hashes() != run.code_sha256 or _protocol_hashes() != run.protocol_sha256:
        raise ValueError("as-of source or protocol changed since the run")
    if _outputs(run) != run.output_sha256:
        raise ValueError("as-of output changed since the run")
    if _json_hash(_metadata(run)) != run.metadata_sha256:
        raise ValueError("as-of metadata changed since the run")
    return {**_metadata(run), "metadata_sha256": run.metadata_sha256,
            "membership_audit": run.membership_audit, "signal_audit": run.signal_audit,
            "candidate_order_audit": run.candidate_orders,
            "benchmark_order_audit": run.benchmark_orders,
            "candidate_ledger_audit": run.candidate_ledger,
            "benchmark_ledger_audit": run.benchmark_ledger,
            "limitations": "Synthetic declaration, source history, publication, adjustment coherence, fills and economic admission remain unverified; file hashes do not bind imported code to runtime."}


def run_asof_fixture(raw_open, raw_close, versions, membership, membership_known_at, session_open_at, *,
                     corporate_actions, trade_status, trade_status_known_at) -> AsOfResearchRun:
    """Run the frozen full calendar using synthetic or otherwise unadmitted inputs.

    This entry point does not verify a caller's synthetic claim and cannot
    admit real data or produce an overall PASS/FAIL. The signal audit may itself
    be UNKNOWN, in which case order checks remain conditional on supplied scores.
    """
    if not isinstance(corporate_actions, list) or not all(isinstance(a, CorporateAction) for a in corporate_actions):
        raise ValueError("corporate_actions must be an explicit action list")
    if not isinstance(raw_close, pd.DataFrame) or not isinstance(raw_close.index, pd.DatetimeIndex):
        raise ValueError("raw close must have a session calendar")
    calendar = raw_close.index
    if calendar.tz is None:
        raise ValueError("session calendar must be timezone-aware")
    inputs = {"raw_open": raw_open, "raw_close": raw_close, "versions": versions,
              "membership": membership, "membership_known_at": membership_known_at,
              "session_open_at": session_open_at, "trade_status": trade_status,
              "trade_status_known_at": trade_status_known_at}
    input_hashes = _inputs_hash(inputs, corporate_actions)
    code_hashes, protocols = _code_hashes(), _protocol_hashes()
    receipt = check_xnys_calendar(calendar, session_open_at, start="2004-01-01", end="2026-01-02")
    signals = _frozen_signals(calendar)
    view = membership_at_close(membership, membership_known_at)
    membership_audit = audit_asof_membership(membership, membership_known_at, list(signals),
                                              view.eligible, view.reason)
    if (membership_audit.get("membership_conformance") != "pass"
            or membership_audit.get("signal_dates_checked") != len(signals)
            or membership_audit.get("cells_checked") != len(signals) * len(raw_close.columns)):
        raise RuntimeError("membership audit did not independently cover the frozen universe")
    asof = momentum_252_21_asof(versions, calendar, view.eligible, list(signals))
    signal_audit = audit_asof_signals(versions, calendar, view.eligible, list(signals),
                                     asof.scores, asof.reasons, asof.observations)
    if signal_audit.get("signal_conformance") not in {"pass", "unknown"}:
        raise ValueError("invalid as-of signal audit status")
    scores = pd.DataFrame(np.nan, index=calendar, columns=raw_close.columns)
    scores.loc[list(signals)] = asof.scores
    execution = opens_as_known_at_session(raw_open, trade_status, trade_status_known_at, session_open_at)
    closing = pd.Series(calendar, index=calendar)
    def replay(benchmark):
        return replay_cash_account(execution.masked_open, raw_close, scores, view.eligible, list(signals),
                                   corporate_actions=corporate_actions, confirmed_complete_corporate_actions=True,
                                   session_open_at=session_open_at, session_close_at=closing, benchmark=benchmark)
    candidate, benchmark = replay(False), replay(True)
    action_columns = [f.name for f in fields(CorporateAction)]
    action_table = pd.DataFrame([asdict(action) for action in corporate_actions], columns=action_columns)
    def account_audits(account, is_benchmark):
        ledger = audit_ledger(account.daily, account.positions, account.orders, account.events,
                              execution.masked_open, raw_close, session_open_at, closing, account.stock_receivables)
        order = audit_orders_from_scores(execution.masked_open, raw_close, membership, membership_known_at, scores,
                                         account.daily, account.positions, account.orders, account.selections,
                                         account.events, action_table, benchmark=is_benchmark,
                                         stock_receivables=account.stock_receivables)
        if order["signal_dates"] != len(signals):
            raise RuntimeError("conditional order audit did not cover the frozen schedule")
        return ledger, order
    candidate_ledger, candidate_orders = account_audits(candidate, False)
    benchmark_ledger, benchmark_orders = account_audits(benchmark, True)
    def path(account):
        return describe_account_path(account.daily, account.positions, raw_close, account.orders,
                                     account.stock_receivables, initial_nav=INITIAL_CASH,
                                     membership_reasons=view.reason, tradability_reasons=execution.reason,
                                     signal_dates=signals)
    candidate_path, benchmark_path = path(candidate), path(benchmark)
    evaluation = evaluate_oos(candidate.daily, candidate.orders, benchmark.daily, benchmark.orders,
                              expected_calendar=calendar, session_opens=session_open_at,
                              evidence={"pit": None, "calendar": None, "ledger": None, "independent_audit": None})
    if evaluation.status != "UNKNOWN":
        raise RuntimeError("unadmitted account must remain UNKNOWN")
    if (_inputs_hash(inputs, corporate_actions) != input_hashes or _code_hashes() != code_hashes
            or _protocol_hashes() != protocols):
        raise RuntimeError("as-of input, code or protocol changed during the run")
    runtime = {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pd.__version__,
               "exchange_calendars": version("exchange_calendars")}
    result = AsOfResearchRun(candidate, benchmark, asof, scores, view.reason, execution.masked_open,
                             execution.can_execute, execution.reason, signals, membership_audit, signal_audit,
                             candidate_ledger, benchmark_ledger, candidate_orders, benchmark_orders,
                             candidate_path, benchmark_path, evaluation, receipt, inputs, corporate_actions,
                             input_hashes, code_hashes, protocols, runtime, {}, "")
    result.output_sha256 = _outputs(result)
    result.metadata_sha256 = _json_hash(_metadata(result))
    return result
