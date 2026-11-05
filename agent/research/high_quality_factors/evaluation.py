"""Evaluate the frozen 2022-2025 account gate on aligned daily ledgers.

This is a numerical component, not an audit or evidence validator. Evidence
states are assertions supplied by the caller; TRUE cannot establish any audit
or admit the account. ``numeric_status`` reports the arithmetic criteria only;
``status`` never becomes PASS from caller assertions. No prices, selections,
orders or corporate actions are independently reconstructed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np
import pandas as pd

from research.high_quality_factors.calendar_check import check_xnys_calendar


YEARS = (2022, 2023, 2024, 2025)
EVIDENCE = ("pit", "calendar", "ledger", "independent_audit")
FEE_RATE = 0.001  # frozen 10 basis points per executed notional


@dataclass(frozen=True)
class AccountStats:
    total_return: float
    annual_returns: dict[int, float | None]  # None when start NAV is zero
    max_drawdown: float  # nonnegative peak-to-trough loss
    fees: float
    executed_orders: int  # nonzero filled-share order rows, not trade count
    traded_notional: float


@dataclass(frozen=True)
class Evaluation:
    status: str  # UNKNOWN: this evaluator does not independently verify evidence
    reasons: tuple[str, ...]
    candidate: AccountStats | None
    benchmark: AccountStats | None
    total_excess: float | None  # arithmetic difference of total net returns
    annual_excess: dict[int, float | None] | None
    passing_years: int | None
    calendar_receipt: Mapping[str, str | int] | None = None
    numeric_status: str = "UNKNOWN"  # arithmetic criteria only, not a research gate
    numeric_reasons: tuple[str, ...] = ()


def _market_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Use New York session dates even if timestamps are presented in UTC."""
    return index if index.tz is None else index.tz_convert("America/New_York")


def _calendar(index: pd.Index) -> None:
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError("calendar must be a DatetimeIndex")
    if not len(index) or index.hasnans or not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError("calendar must be nonempty, sorted and unique")
    # A daily cash ledger must have at most one observation per local date.
    if len(set(_market_dates(index).date)) != len(index):
        raise ValueError("calendar must contain at most one bar per session date")


def _ledger(daily: pd.DataFrame, orders: pd.DataFrame, calendar: pd.DatetimeIndex) -> None:
    if not isinstance(daily, pd.DataFrame) or not daily.index.equals(calendar):
        raise ValueError("ledger must exactly match the supplied calendar")
    if not {"nav", "fees", "traded_notional"}.issubset(daily.columns):
        raise ValueError("ledger requires nav, fees and traded_notional")
    # Pandas will silently turn booleans into 0/1 and can discard the
    # imaginary part of complex columns during astype(float). Neither is an
    # economic ledger observation, even when conversion appears to succeed.
    for label in ("nav", "fees", "traded_notional"):
        column = daily[label]
        if not isinstance(column, pd.Series):
            raise ValueError("ledger field names must be unique")
        if (pd.api.types.is_bool_dtype(column.dtype)
                or pd.api.types.is_complex_dtype(column.dtype)
                or (not pd.api.types.is_numeric_dtype(column.dtype)
                    and any(isinstance(value, (bool, np.bool_, complex, np.complexfloating))
                            for value in column.array))):
            raise ValueError(f"ledger {label} must not contain boolean or complex values")
    try:
        values = daily[["nav", "fees", "traded_notional"]].astype(float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("ledger values must be numeric") from exc
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("ledger values must be finite")
    if (values["nav"] < 0).any() or (values[["fees", "traded_notional"]] < 0).any().any():
        raise ValueError("NAV, fees and traded notional must be nonnegative")
    required = {"date", "filled_shares", "fee", "price"}
    if not isinstance(orders, pd.DataFrame) or not required.issubset(orders.columns):
        raise ValueError("orders require date, filled_shares, fee and price")
    fee_by_date = pd.Series(0.0, index=calendar)
    traded_by_date = pd.Series(0.0, index=calendar)
    for row in orders.itertuples(index=False):
        if any(isinstance(getattr(row, name), (bool, np.bool_, complex, np.complexfloating))
               for name in ("filled_shares", "fee")):
            raise ValueError("order shares and fee must not be boolean or complex")
        try:
            date = pd.Timestamp(getattr(row, "date"))
            shares = float(getattr(row, "filled_shares"))
            fee = float(getattr(row, "fee"))
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid order date, shares or fee") from exc
        if pd.isna(date) or date not in calendar or not np.isfinite(shares) or not np.isfinite(fee) or fee < 0:
            raise ValueError("invalid order date, shares or fee")
        price = getattr(row, "price")
        if shares:
            if isinstance(price, (bool, np.bool_)):
                raise ValueError("filled order requires a non-boolean price")
            if isinstance(price, (complex, np.complexfloating)):
                raise ValueError("filled order requires a real, non-complex price")
            try:
                price = float(price)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("filled order requires a positive finite price") from exc
            if not np.isfinite(price) or price <= 0:
                raise ValueError("filled order requires a positive finite price")
            notional = abs(shares) * price
            expected_fee = notional * FEE_RATE
            if (not np.isfinite(notional) or notional <= 0 or not np.isfinite(expected_fee)
                    or expected_fee <= 0):
                raise ValueError("nonzero fill has unrepresentable notional or 10bp fee")
            if fee <= 0:
                raise ValueError("filled order requires a positive frozen 10bp fee")
            if not np.isclose(fee, expected_fee, rtol=1e-10, atol=0.0):
                raise ValueError("filled order does not use the frozen 10bp fee")
            traded_by_date.loc[date] += notional
        elif fee != 0:
            raise ValueError("unfilled order cannot incur a trade fee")
        fee_by_date.loc[date] += fee
    if not np.allclose(fee_by_date, values["fees"], rtol=1e-10, atol=1e-7):
        raise ValueError("daily fees do not reconcile with order fees")
    if not np.allclose(traded_by_date, values["traded_notional"], rtol=1e-10, atol=1e-7):
        raise ValueError("daily traded notional does not reconcile with orders")


def _stats(daily: pd.DataFrame, orders: pd.DataFrame, oos: np.ndarray) -> AccountStats:
    nav = daily["nav"].astype(float)
    positions = np.flatnonzero(oos)
    start, end = int(positions[0]), int(positions[-1])
    anchor = float(nav.iloc[start - 1])
    if anchor <= 0:
        raise ValueError("OOS anchor NAV must be positive to define returns")
    annual: dict[int, float | None] = {}
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        for year in YEARS:
            rows = np.flatnonzero(oos & (_market_dates(daily.index).year == year))
            year_anchor = float(nav.iloc[rows[0] - 1])
            annual[year] = float(nav.iloc[rows[-1]] / year_anchor - 1.0) if year_anchor > 0 else None
        path = np.concatenate(([anchor], nav.iloc[start : end + 1].to_numpy(dtype=float)))
        drawdown = float(np.max(1.0 - path / np.maximum.accumulate(path)))
        total_return = float(nav.iloc[end] / anchor - 1.0)
        fees = float(daily.loc[oos, "fees"].astype(float).sum())
        traded_notional = float(daily.loc[oos, "traded_notional"].astype(float).sum())
    finite_metrics = [total_return, drawdown, fees, traded_notional]
    finite_metrics.extend(value for value in annual.values() if value is not None)
    if not all(np.isfinite(value) for value in finite_metrics):
        raise ValueError("non-finite derived account statistic")
    dates = set(daily.index[oos])
    count = sum(pd.Timestamp(row.date) in dates and float(row.filled_shares) != 0 for row in orders.itertuples(index=False))
    return AccountStats(
        total_return=total_return, annual_returns=annual,
        max_drawdown=drawdown, fees=fees,
        executed_orders=int(count), traded_notional=traded_notional,
    )


def evaluate_oos(
    candidate: pd.DataFrame,
    candidate_orders: pd.DataFrame,
    benchmark: pd.DataFrame,
    benchmark_orders: pd.DataFrame,
    *,
    expected_calendar: pd.DatetimeIndex,
    evidence: Mapping[str, bool | None],
    session_opens: pd.Series | None = None,
    verified_failures: Mapping[str, str] | None = None,
) -> Evaluation:
    """Compute the frozen OOS gate using continuous, already costed ledgers.

    The two ledgers must match the same *complete* supplied session calendar,
    including a close before 2022. They must each contain 2022-2025 sessions;
    each year's first return uses the immediately preceding ledger NAV, keeping
    cross-year positions and cash intact. OOS drawdown includes the pre-2022
    NAV anchor. The pinned XNYS reference must independently match every open
    and close from 2021-12-31 through 2025-12-31. ``session_opens`` must be
    timezone-aware and indexed by the complete supplied close calendar. If
    this calendar cannot be checked, no economic PASS or FAIL can be issued.

    ``numeric_status`` reports whether the supplied NAV values satisfy the
    fixed arithmetic thresholds, irrespective of caller evidence assertions.
    It does not prove that NAV, positions, signals or source data are valid.
    Overall ``status`` is UNKNOWN even when all evidence booleans are True;
    this function cannot verify them. The legacy ``verified_failures`` input
    is also a caller assertion, despite its name: its findings are retained as
    caller-reported and unverified reasons, and block promotion without
    converting an unverified assertion into an overall FAIL. Actual admission
    or rejection requires a separate independently reviewed evidence gate.
    Invalid/missing ledger or calendar inputs make the numeric outcome UNKNOWN;
    no partial metrics are emitted.
    """
    if not isinstance(evidence, Mapping) or set(evidence) - set(EVIDENCE):
        raise ValueError("evidence has unrecognized keys")
    if any(value is not None and not isinstance(value, bool) for value in evidence.values()):
        raise ValueError("evidence values must be bool or None")
    if verified_failures is None:
        verified_failures = {}
    if (not isinstance(verified_failures, Mapping)
            or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip()
                   for k, v in verified_failures.items())):
        raise ValueError("verified_failures must map nonempty names to nonempty findings")
    failures = tuple(f"caller-reported failure (unverified) {name}: {detail}" for name, detail in sorted(verified_failures.items()))
    try:
        _calendar(expected_calendar)
        _ledger(candidate, candidate_orders, expected_calendar)
        _ledger(benchmark, benchmark_orders, expected_calendar)
        market_dates = _market_dates(expected_calendar)
        oos = np.asarray((market_dates.year >= YEARS[0]) & (market_dates.year <= YEARS[-1]))
        positions = np.flatnonzero(oos)
        if not len(positions) or positions[0] == 0:
            raise ValueError("OOS requires a preceding NAV session")
        anchor = market_dates[positions[0] - 1]
        if anchor.year != 2021 or anchor.month != 12 or anchor.day < 24:
            raise ValueError("OOS anchor must be a late-December 2021 session")
        for year in YEARS:
            rows = market_dates[oos & (market_dates.year == year)]
            if (not len(rows) or rows[0].month != 1 or rows[0].day > 7
                    or rows[-1].month != 12 or rows[-1].day < 24):
                raise ValueError(f"OOS calendar lacks beginning or end of {year}")
        if not isinstance(session_opens, pd.Series) or not session_opens.index.equals(expected_calendar):
            raise ValueError("session opens must align exactly with the supplied calendar")
        reference_start = pd.Timestamp("2021-12-31").date()
        reference_end = pd.Timestamp("2025-12-31").date()
        reference_mask = np.asarray((market_dates.date >= reference_start) & (market_dates.date <= reference_end))
        reference_closes = expected_calendar[reference_mask]
        calendar_receipt = check_xnys_calendar(
            reference_closes, session_opens.loc[reference_closes],
            start="2021-12-31", end="2025-12-31",
        )
        a = _stats(candidate, candidate_orders, oos)
        b = _stats(benchmark, benchmark_orders, oos)
        total_excess = a.total_return - b.total_return
        annual_excess = {
            year: (a.annual_returns[year] - b.annual_returns[year])
            if a.annual_returns[year] is not None and b.annual_returns[year] is not None else None
            for year in YEARS
        }
        if not np.isfinite(total_excess) or any(value is not None and not np.isfinite(value)
                                                 for value in annual_excess.values()):
            raise ValueError("non-finite derived excess return")
    except (ValueError, TypeError, RuntimeError) as exc:
        return Evaluation(status="UNKNOWN",
                          reasons=failures + (f"unusable inputs: {exc}",),
                          candidate=None, benchmark=None, total_excess=None,
                          annual_excess=None, passing_years=None,
                          numeric_status="UNKNOWN", numeric_reasons=(f"unusable inputs: {exc}",))
    passing_years = sum(value is not None and value > 0 for value in annual_excess.values())
    unknown_years = sum(value is None for value in annual_excess.values())
    missing = tuple(name for name in EVIDENCE if evidence.get(name) is not True)
    numeric_reasons: list[str] = []
    if total_excess <= 0:
        numeric_reasons.append("OOS net excess return is not positive")
    if a.max_drawdown > 0.35:
        numeric_reasons.append("OOS maximum drawdown exceeds 35%")
    if passing_years + unknown_years < 3:
        numeric_reasons.append("fewer than three OOS years have positive net excess")
    if numeric_reasons:
        numeric_status = "FAIL"
    elif passing_years < 3:
        numeric_status = "UNKNOWN"
        numeric_reasons.append("some annual returns are undefined because beginning NAV is zero")
    else:
        numeric_status = "PASS"

    reasons = list(failures)
    if missing:
        reasons.append("unverified evidence: " + ", ".join(missing))
    reasons.append("caller evidence assertions are not independent verification")
    reasons.extend(f"numeric only: {reason}" for reason in numeric_reasons)
    return Evaluation(status="UNKNOWN", reasons=tuple(reasons),
                      candidate=a, benchmark=b, total_excess=total_excess,
                      annual_excess=annual_excess, passing_years=passing_years,
                      calendar_receipt=calendar_receipt, numeric_status=numeric_status,
                      numeric_reasons=tuple(numeric_reasons))
