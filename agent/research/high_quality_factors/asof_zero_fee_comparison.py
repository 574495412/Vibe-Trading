"""Separate zero-model-cost counterfactual for an unadmitted as-of fixture.

This module never changes the frozen 10bp account or its OOS gate. A zero-fee
replay uses the same supplied signals and prices, but its own cash, positions,
orders and returns. No source, fill, fee or account result is authenticated.
"""

from dataclasses import asdict, dataclass, fields
from hashlib import sha256
from math import isfinite
from pathlib import Path

import pandas as pd

from research.high_quality_factors.account_path_diagnostics import describe_account_path
from research.high_quality_factors.asof_research_runner import AsOfResearchRun, summarize_asof_run
from research.high_quality_factors.cash_replay import INITIAL_CASH, CorporateAction, ZeroFeeReplay, replay_zero_fee_counterfactual
from research.high_quality_factors.ledger_audit import audit_zero_fee_ledger
from research.high_quality_factors.membership import membership_at_close
from research.high_quality_factors.research_runner import _frame_hash, _json_hash
from research.high_quality_factors.strategy_audit import audit_zero_fee_orders_from_scores


SCENARIO = "zero_fee_counterfactual"
LIMITATIONS = [
    "Both accounts are synthetic or unadmitted; source, security identity, publication and adjustment vintages remain unverified.",
    "Zero-model-cost is a hypothetical with no modeled commission or slippage, not an executable or guaranteed gross return.",
    "Separate account paths can change cash, holdings and fills; return differences are not the sum of recorded fees.",
    "The frozen 10bp OOS gate is unchanged; no counterfactual outcome establishes admission, paper or live performance.",
    "Normalized checksums are not signatures, original source bytes, transformation proof or runtime authentication.",
]


@dataclass
class ZeroFeeComparison:
    net_run: AsOfResearchRun
    candidate: ZeroFeeReplay
    benchmark: ZeroFeeReplay
    candidate_ledger: dict
    benchmark_ledger: dict
    candidate_orders: dict
    benchmark_orders: dict
    candidate_path: dict
    benchmark_path: dict
    comparison: dict
    net_receipt_sha256: str
    source_sha256: dict
    protocol_sha256: dict
    output_sha256: dict
    metadata_sha256: str


def _sources():
    base = Path(__file__).resolve().parent
    return {"asof_zero_fee_comparison.py": sha256((base / "asof_zero_fee_comparison.py").read_bytes()).hexdigest()}


def _protocols():
    base = Path(__file__).resolve().parent
    return {"ASOF_ZERO_FEE_COMPARISON.md": sha256((base / "ASOF_ZERO_FEE_COMPARISON.md").read_bytes()).hexdigest()}


def _selections(account):
    return [{"date": pd.Timestamp(day).isoformat(), "ids": list(ids) if ids is not None else None}
            for day, ids in sorted(account.selections.items())]


def _outputs(value):
    result = {}
    for label in ("candidate", "benchmark"):
        account = getattr(value, label)
        if not isinstance(account, ZeroFeeReplay) or account.cost_scenario != SCENARIO:
            raise ValueError("counterfactual account has incorrect scenario")
        for field in ("daily", "positions", "orders", "events", "stock_receivables"):
            result[f"zero_{label}.{field}"] = _frame_hash(getattr(account, field))
        result[f"zero_{label}.selections"] = _json_hash(_selections(account))
        result[f"zero_{label}.ledger_audit"] = _json_hash(getattr(value, f"{label}_ledger"))
        result[f"zero_{label}.order_audit"] = _json_hash(getattr(value, f"{label}_orders"))
        result[f"zero_{label}.path_diagnostics"] = _json_hash(getattr(value, f"{label}_path"))
    result["comparison"] = _json_hash(value.comparison)
    result["net.evaluation"] = _json_hash(asdict(value.net_run.evaluation))
    result["net.research_receipt"] = _json_hash(summarize_asof_run(value.net_run))
    return result


def _metadata(value):
    return {"status": "NOT_ADMITTED", "scenario": SCENARIO,
            "net_metadata_sha256": value.net_run.metadata_sha256,
            "net_receipt_sha256": value.net_receipt_sha256,
            "net_input_sha256": value.net_run.input_sha256,
            "net_code_sha256": value.net_run.code_sha256,
            "net_output_sha256": value.net_run.output_sha256,
            "source_sha256": value.source_sha256, "protocol_sha256": value.protocol_sha256,
            "output_sha256": value.output_sha256, "limitations": LIMITATIONS}


def summarize_zero_fee_comparison(value: ZeroFeeComparison) -> dict:
    """Revalidate the source run, all outputs and own source before a receipt."""
    if not isinstance(value, ZeroFeeComparison):
        raise ValueError("expected a ZeroFeeComparison")
    receipt = summarize_asof_run(value.net_run)
    if _json_hash(receipt) != value.net_receipt_sha256:
        raise ValueError("source net run changed since comparison")
    if _sources() != value.source_sha256 or _protocols() != value.protocol_sha256:
        raise ValueError("comparison code or protocol changed since run")
    if _outputs(value) != value.output_sha256:
        raise ValueError("zero-fee comparison output changed since run")
    if _json_hash(_metadata(value)) != value.metadata_sha256:
        raise ValueError("zero-fee comparison metadata changed since run")
    return {**_metadata(value), "metadata_sha256": value.metadata_sha256,
            "comparison": value.comparison,
            "candidate_ledger_audit": value.candidate_ledger,
            "benchmark_ledger_audit": value.benchmark_ledger,
            "candidate_order_audit": value.candidate_orders,
            "benchmark_order_audit": value.benchmark_orders}


def _return_for_year(path, year):
    item = path.get("years", {}).get(str(year), {})
    value = item.get("net_return") if item.get("status") == "AVAILABLE" else None
    return float(value) if value is not None and isfinite(value) else None


def _oos_return(account):
    daily = account.daily
    local_year = daily.index.tz_convert("America/New_York").year
    oos = (local_year >= 2022) & (local_year <= 2025)
    where = [i for i, flag in enumerate(oos) if flag]
    if not where or where[0] == 0:
        return None
    anchor = float(daily.nav.iloc[where[0] - 1])
    end = float(daily.nav.iloc[where[-1]])
    if not isfinite(anchor) or not isfinite(end) or anchor <= 0 or end < 0:
        return None
    value = end / anchor - 1.0
    return value if isfinite(value) else None


def _subtract(left, right):
    if left is None or right is None:
        return None
    value = left - right
    return value if isfinite(value) else None


def _period(net_candidate, net_benchmark, zero_candidate, zero_benchmark):
    return {"net_candidate": net_candidate, "net_benchmark": net_benchmark,
            "zero_fee_candidate": zero_candidate, "zero_fee_benchmark": zero_benchmark,
            "net_excess": _subtract(net_candidate, net_benchmark),
            "zero_fee_excess": _subtract(zero_candidate, zero_benchmark),
            "candidate_zero_minus_net": _subtract(zero_candidate, net_candidate),
            "benchmark_zero_minus_net": _subtract(zero_benchmark, net_benchmark),
            "status": "AVAILABLE" if all(x is not None for x in
                                        (net_candidate, net_benchmark, zero_candidate, zero_benchmark)) else "UNKNOWN"}


def run_zero_fee_comparison(run: AsOfResearchRun) -> ZeroFeeComparison:
    """Build two separately funded zero-model-cost synthetic/unadmitted paths."""
    net_receipt = summarize_asof_run(run)
    if run.evaluation.status != "UNKNOWN":
        raise ValueError("net research gate must remain UNKNOWN")
    source_hashes, protocols = _sources(), _protocols()
    inputs = run.input_frames
    calendar, raw_close = inputs["raw_close"].index, inputs["raw_close"]
    opening = inputs["session_open_at"]
    closing = pd.Series(calendar, index=calendar)
    membership, known = inputs["membership"], inputs["membership_known_at"]
    view = membership_at_close(membership, known)
    action_table = pd.DataFrame([asdict(action) for action in run.actions],
                                columns=[field.name for field in fields(CorporateAction)])
    def replay(benchmark):
        return replay_zero_fee_counterfactual(run.execution_open, raw_close, run.scores, view.eligible,
                                              list(run.signal_dates), corporate_actions=run.actions,
                                              confirmed_complete_corporate_actions=True,
                                              session_open_at=opening, session_close_at=closing, benchmark=benchmark)
    candidate, benchmark = replay(False), replay(True)
    if candidate.selections != run.candidate.selections or benchmark.selections != run.benchmark.selections:
        raise ValueError("zero-fee selections differ from frozen signals")
    def inspect(account, is_benchmark):
        ledger = audit_zero_fee_ledger(account.daily, account.positions, account.orders, account.events,
                                       run.execution_open, raw_close, opening, closing, account.stock_receivables)
        orders = audit_zero_fee_orders_from_scores(run.execution_open, raw_close, membership, known, run.scores,
                                                   account.daily, account.positions, account.orders,
                                                   account.selections, account.events, action_table,
                                                   benchmark=is_benchmark, stock_receivables=account.stock_receivables)
        if (ledger.get("cost_scenario") != SCENARIO or orders.get("cost_scenario") != SCENARIO
                or orders.get("signal_dates") != len(run.signal_dates)):
            raise ValueError("zero-fee audits did not cover the frozen scenario")
        path = describe_account_path(account.daily, account.positions, raw_close, account.orders,
                                     account.stock_receivables, initial_nav=INITIAL_CASH,
                                     membership_reasons=run.membership_reasons,
                                     tradability_reasons=run.tradability_reasons, signal_dates=run.signal_dates)
        return ledger, orders, path
    candidate_ledger, candidate_orders, candidate_path = inspect(candidate, False)
    benchmark_ledger, benchmark_orders, benchmark_path = inspect(benchmark, True)
    years = {str(year): _period(_return_for_year(run.candidate_path, year),
                                _return_for_year(run.benchmark_path, year),
                                _return_for_year(candidate_path, year),
                                _return_for_year(benchmark_path, year)) for year in range(2005, 2026)}
    net_candidate_oos = run.evaluation.candidate.total_return if run.evaluation.candidate is not None else None
    net_benchmark_oos = run.evaluation.benchmark.total_return if run.evaluation.benchmark is not None else None
    oos = _period(net_candidate_oos, net_benchmark_oos,
                  _oos_return(candidate), _oos_return(benchmark))
    comparison = {"status": "DESCRIPTIVE_ONLY_NOT_ADMITTED", "scenario": SCENARIO,
                  "annual": years, "oos_2022_2025": oos,
                  "net_gate_status": run.evaluation.status,
                  "net_numeric_status": run.evaluation.numeric_status,
                  "basis": "each account uses its own preceding-period NAV; returns are arithmetic differences",
                  "limitations": LIMITATIONS}
    if summarize_asof_run(run) != net_receipt or _sources() != source_hashes or _protocols() != protocols:
        raise RuntimeError("source run, comparison code or protocol changed during computation")
    result = ZeroFeeComparison(run, candidate, benchmark, candidate_ledger, benchmark_ledger,
                               candidate_orders, benchmark_orders, candidate_path, benchmark_path,
                               comparison, _json_hash(net_receipt), source_hashes, protocols, {}, "")
    result.output_sha256 = _outputs(result)
    result.metadata_sha256 = _json_hash(_metadata(result))
    return result
