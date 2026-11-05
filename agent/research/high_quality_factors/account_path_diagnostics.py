"""Descriptive diagnostics on an existing research cash-account path.

This module is not a replay, independent ledger audit, data-admission gate,
or zero-fee counterfactual. It does not infer source completeness, taxes,
market impact, or execution quality. Missing inputs yield UNKNOWN in the
affected section instead of being treated as zero.
"""
from __future__ import annotations

from collections import Counter
from math import isclose, isfinite

import numpy as np
import pandas as pd

from research.high_quality_factors.price_types import reject_invalid_price_types


def _number(value):
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating, str, bytes)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _aligned(panel, index, columns):
    return (isinstance(panel, pd.DataFrame) and panel.index.equals(index)
            and panel.columns.equals(columns))


def _unknown(reason):
    return {"status": "UNKNOWN", "reason": reason}


def _order_daily(orders, index, ids):
    """Reconstruct order totals rather than trusting daily notional assertions."""
    fields = {"date", "id", "requested_shares", "filled_shares", "price", "fee", "status"}
    if not isinstance(orders, pd.DataFrame) or not fields.issubset(orders.columns):
        return None, "missing order ledger or required order fields"
    if orders.duplicated(["date", "id"]).any():
        return None, "duplicate order date and security"
    grouped = {date: {"notional": 0.0, "fees": 0.0, "statuses": Counter(), "ids": []} for date in index}
    valid_status = {"filled", "partial", "unfilled", "cancelled_event"}
    for row in orders.itertuples(index=False):
        if row.date not in grouped or row.id not in ids or row.status not in valid_status:
            return None, "order has unknown session, security or status"
        requested, filled, fee = map(_number, (row.requested_shares, row.filled_shares, row.fee))
        if requested is None or filled is None or fee is None or fee < 0 or requested == 0:
            return None, "invalid requested shares, filled shares or fee"
        # Share-count absolute tolerances can disguise material notional at
        # high prices. Match the replay's exact fill/status rules; compare
        # signs directly to avoid underflow in requested * filled.
        if abs(filled) > abs(requested) or (filled != 0 and (filled < 0) != (requested < 0)):
            return None, "fill exceeds or opposes the request"
        if row.status == "filled" and filled != requested:
            return None, "filled status disagrees with filled quantity"
        if row.status == "partial" and (filled == 0 or filled == requested):
            return None, "partial status disagrees with filled quantity"
        if row.status in {"unfilled", "cancelled_event"} and filled != 0:
            return None, "unfilled or cancelled order contains a fill"
        missing = pd.isna(row.price)
        if not isinstance(missing, (bool, np.bool_)):
            return None, "invalid order price"
        price = None if missing else _number(row.price)
        if (not missing and (price is None or price <= 0)) or (filled and price is None):
            return None, "order price must be positive real or missing"
        if row.status == "cancelled_event" and price is not None:
            return None, "event-cancelled order must not contain a price"
        if not filled and fee != 0:
            return None, "unfilled order incurs a fee"
        record = grouped[row.date]
        record["notional"] += abs(filled) * price if filled else 0.0
        record["fees"] += fee
        record["statuses"][row.status] += 1
        record["ids"].append((row.id, row.status, price))
    return grouped, None


def describe_account_path(daily, positions, closes, orders, stock_receivables, *,
                          initial_nav, membership_reasons=None,
                          tradability_reasons=None, signal_dates=None):
    """Compute daily exposures, turnover and recorded-fee contributions.

    ``initial_nav`` is the actual opening account capital before the first
    daily bar, not a caller claim of data authenticity. Daily turnover is
    gross traded notional (buys plus sells) divided by previous close NAV;
    the first row uses ``initial_nav``. Period turnover is the sum of these
    daily ratios, not a half-turnover or annualized number. The pre-recorded-
    fee contribution is ``(NAV[t] - NAV[t-1] + recorded_fee[t]) / NAV[t-1]``
    on the *same executed path*. It is not the return of a zero-fee replay.
    The supplied path must have no external cash flows, as in the frozen
    research contract; this function cannot prove that assumption.

    All nonzero positions and undelivered stock claims require positive
    closing prices. Cash and stock receivables are distinct; their values
    remain in NAV but are not spendable cash. Coverage is described from
    supplied reason panels only and does not prove the universe or sources.
    """
    if not isinstance(daily, pd.DataFrame) or not isinstance(daily.index, pd.DatetimeIndex):
        return {"status": "UNKNOWN", "reason": "missing daily ledger with datetime index"}
    index = daily.index
    if not len(index) or index.tz is None or index.hasnans or not index.is_unique or not index.is_monotonic_increasing:
        return {"status": "UNKNOWN", "reason": "invalid daily calendar"}
    if len(set(index.tz_convert("America/New_York").date)) != len(index):
        return {"status": "UNKNOWN", "reason": "multiple account bars for one local session"}
    if (not isinstance(positions, pd.DataFrame) or not positions.index.equals(index)
            or isinstance(positions.columns, pd.MultiIndex) or not positions.columns.is_unique
            or not len(positions.columns) or any(not isinstance(v, str) or not v.strip() for v in positions.columns)):
        return {"status": "UNKNOWN", "reason": "missing or misaligned position panel"}
    ids = positions.columns
    required = {"nav", "cash", "receivables", "stock_receivable_value", "fees", "traded_notional"}
    if not required.issubset(daily.columns):
        return {"status": "UNKNOWN", "reason": "daily ledger lacks required accounting fields"}
    opening_nav = _number(initial_nav)
    if opening_nav is None or opening_nav <= 0:
        return {"status": "UNKNOWN", "reason": "invalid opening NAV"}

    aligned_marks = _aligned(closes, index, ids) and _aligned(stock_receivables, index, ids)
    if aligned_marks:
        try:
            for panel in (positions, closes, stock_receivables):
                reject_invalid_price_types(panel, "account diagnostics")
            pos = positions.to_numpy(dtype=float, na_value=np.nan)
            px = closes.to_numpy(dtype=float, na_value=np.nan)
            claims = stock_receivables.to_numpy(dtype=float, na_value=np.nan)
        except (ValueError, TypeError, OverflowError):
            aligned_marks = False
    grouped, order_error = _order_daily(orders, index, ids)
    records = []
    previous = opening_nav
    for i, date in enumerate(index):
        row = daily.iloc[i]
        nav, cash, cash_claim, stock_value, fee, declared_notional = (
            _number(row[key]) for key in ("nav", "cash", "receivables", "stock_receivable_value", "fees", "traded_notional")
        )
        usable_nav = nav is not None and nav >= 0
        base = previous if previous is not None and previous > 0 else None
        net = (nav / base - 1.0) if usable_nav and base is not None else None
        reason = None
        if grouped is None:
            reason = order_error
        elif fee is None or declared_notional is None or fee < 0 or declared_notional < 0:
            reason = "missing or invalid daily fee or notional"
        elif not (isclose(fee, grouped[date]["fees"], rel_tol=1e-10, abs_tol=1e-7)
                  and isclose(declared_notional, grouped[date]["notional"], rel_tol=1e-10, abs_tol=1e-7)):
            reason = "daily fee or notional does not reconcile with orders"
        turnover = grouped[date]["notional"] / base if reason is None and base is not None else None
        gross_path = (nav - base + fee) / base if reason is None and usable_nav and base is not None else None

        exposure = None
        exposure_reason = None
        if not aligned_marks:
            exposure_reason = "missing, misaligned or invalid position, closing-price or stock-claim panels"
        elif not usable_nav or nav <= 0 or any(x is None or x < 0 for x in (cash, cash_claim, stock_value)):
            exposure_reason = "missing or invalid NAV, cash or receivables"
        else:
            p, c, marks = pos[i], claims[i], px[i]
            if (not np.isfinite(p).all() or not np.isfinite(c).all() or (p < 0).any() or (c < 0).any()
                    or ((p + c > 0) & (~np.isfinite(marks) | (marks <= 0))).any()):
                exposure_reason = "invalid quantities or missing held/claim close"
            else:
                held_value = float(np.dot(p[p > 0], marks[p > 0]))
                claim_value = float(np.dot(c[c > 0], marks[c > 0]))
                if (not isclose(claim_value, stock_value, rel_tol=1e-10, abs_tol=1e-6)
                        or not isclose(held_value + claim_value + cash + cash_claim, nav, rel_tol=1e-10, abs_tol=1e-6)):
                    exposure_reason = "marked holdings or claims do not reconcile to NAV"
                else:
                    exposure = {"invested_holdings": held_value / nav, "cash": cash / nav,
                                "cash_receivables": cash_claim / nav,
                                "stock_receivables": claim_value / nav}
        records.append({"date": date.isoformat(), "nav": nav if usable_nav else None,
                        "previous_nav": base, "net_return": net,
                        "turnover": turnover, "same_path_before_recorded_fees_return": gross_path,
                        "recorded_fees": fee if reason is None else None,
                        "order_status_counts": dict(grouped[date]["statuses"]) if grouped is not None else None,
                        "order_reconciliation": "PASS" if reason is None else "UNKNOWN",
                        "order_reason": reason, "exposures": exposure,
                        "exposure_status": "PASS" if exposure is not None else "UNKNOWN",
                        "exposure_reason": exposure_reason})
        previous = nav if usable_nav else None

    def summarize(part):
        result = {"status": "UNKNOWN", "sessions": len(part), "turnover_sum": None,
                  "net_return": None, "same_path_before_recorded_fees_pnl": None,
                  "same_path_before_recorded_fees_contribution_rate": None,
                  "recorded_fees": None, "mean_daily_exposures": None}
        if all(r["exposures"] is not None for r in part):
            keys = ("invested_holdings", "cash", "cash_receivables", "stock_receivables")
            result["mean_daily_exposures"] = {key: sum(r["exposures"][key] for r in part) / len(part)
                                               for key in keys}
        anchor = part[0]["previous_nav"]
        if (anchor is not None and anchor > 0
                and all(r["turnover"] is not None and r["recorded_fees"] is not None
                        and r["nav"] is not None for r in part)):
            fees = sum(r["recorded_fees"] for r in part)
            result.update({"status": "AVAILABLE", "turnover_sum": sum(r["turnover"] for r in part),
                           "net_return": part[-1]["nav"] / anchor - 1.0,
                           "same_path_before_recorded_fees_pnl": part[-1]["nav"] - anchor + fees,
                           "same_path_before_recorded_fees_contribution_rate":
                               (part[-1]["nav"] - anchor + fees) / anchor,
                           "recorded_fees": fees})
        return result

    period = summarize(records)
    local_years = index.tz_convert("America/New_York").year
    years = {str(year): summarize([row for row, y in zip(records, local_years) if y == year])
             for year in sorted(set(local_years))}

    coverage = {"membership": _unknown("missing membership reasons or signal dates"),
                "order_tradability": _unknown("missing order ledger or tradability reasons")}
    if (_aligned(membership_reasons, index, ids) and isinstance(signal_dates, (list, tuple, pd.Index)) and len(signal_dates) > 0
            and len(signal_dates) == len(set(signal_dates)) and all(d in index for d in signal_dates)):
        values = membership_reasons.loc[list(signal_dates)].to_numpy().ravel()
        valid_reasons = {"unknown_membership", "missing_known_at", "known_after_close", "known_member", "known_nonmember"}
        if all(isinstance(v, str) and v in valid_reasons for v in values):
            coverage["membership"] = {"status": "AVAILABLE", "signal_dates": len(signal_dates),
                                      "panel_cells": len(values), "reason_counts": dict(Counter(values))}
    orders_reconciled = grouped is not None and all(r["order_reconciliation"] == "PASS" for r in records)
    if orders_reconciled and _aligned(tradability_reasons, index, ids):
        pairs = [(status, tradability_reasons.at[date, security], price) for date in index
                 for security, status, price in grouped[date]["ids"]]
        valid_reasons = {"status_unknown", "known_at_missing", "known_after_open", "blocked", "invalid_open", "allowed"}
        if all(isinstance(reason, str) and reason in valid_reasons for _, reason, _ in pairs):
            if any(status != "cancelled_event" and ((reason == "allowed") != (price is not None))
                   for status, reason, price in pairs):
                coverage["order_tradability"] = _unknown("order price conflicts with tradability reason")
            elif any(status in {"filled", "partial"} and reason != "allowed" for status, reason, _ in pairs):
                coverage["order_tradability"] = _unknown("filled or partially filled order conflicts with tradability reason")
            else:
                counts = Counter(f"{status}|{reason}" for status, reason, _ in pairs)
                coverage["order_tradability"] = {"status": "AVAILABLE", "orders": len(pairs),
                                                 "status_and_reason_counts": dict(counts)}
    statuses = Counter(r["exposure_status"] for r in records)
    order_counts = Counter()
    if grouped is not None:
        for r in records:
            order_counts.update(r["order_status_counts"])
    complete = (period["status"] == "AVAILABLE" and len(statuses) == 1 and statuses.get("PASS") == len(records)
                and all(item["status"] == "AVAILABLE" for item in coverage.values()) and orders_reconciled)
    return {"status": "DESCRIPTIVE_ONLY" if complete else "UNKNOWN", "daily": records, "period": period, "years": years,
            "exposure_days": dict(statuses),
            "orders": ({"status": "AVAILABLE", "status_counts": dict(order_counts)}
                       if orders_reconciled else _unknown(order_error or "order ledger does not reconcile to daily totals")),
            "coverage": coverage,
            "limitations": ["No verification of external source, source completeness, taxes or market impact.",
                            "Fee-before contribution follows the recorded fills and cash constraints; it is not a zero-fee counterfactual.",
                            "Turnover is buys plus sells divided by prior NAV, summed across days; it is not annualized or halved."]}
