"""Independent arithmetic reconstruction of the cash-account event ledger.

This module does not import the replay implementation. It verifies the reported
cash, positions, fees, receivables and marked NAV against orders, actions and
price inputs. Passing says nothing about data completeness, source provenance,
signal selection, fill realism or whether an action was omitted upstream.
"""

from math import isclose, isfinite

import numpy as np
import pandas as pd


def _number(value, label):
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating)):
        raise ValueError(f"invalid {label}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {label}") from exc
    if not isfinite(number):
        raise ValueError(f"invalid {label}")
    return number


def _equal(actual, expected, label):
    if not isclose(_number(actual, label), expected, rel_tol=1e-10, abs_tol=1e-6):
        raise ValueError(f"ledger mismatch: {label}")


def _equal_quantity(actual, expected, label):
    # These quantities reproduce the same order and entitlement operations.
    # A share tolerance can conceal arbitrary value at a high security price.
    if _number(actual, label) != expected:
        raise ValueError(f"ledger mismatch: {label}")


def _audit_ledger(daily, positions, orders, events, opens, closes, session_open_at=None, session_close_at=None,
                  stock_receivables=None, *, _fee_rate):
    """Reconstruct ledger arithmetic; raise on inconsistent or incomplete rows.

    Session actions are processed before payments and orders. A cash claim is
    payable before the first opening or close no earlier than actual availability.
    Eventful ledgers require timezone-aware session openings and closes. Each
    fill is checked against the supplied open and the fixed scenario fee. The
    source must independently establish that sessions and event rows are
    complete; this reconstruction is deliberately not a performance gate.
    """
    if type(_fee_rate) is not float or _fee_rate not in (0.0, 0.001):
        raise ValueError("only frozen 10bp or zero-fee diagnostic scenarios are supported")
    frames = (daily, positions, orders, events, opens, closes)
    if any(not isinstance(x, pd.DataFrame) for x in frames):
        raise ValueError("ledger inputs must be DataFrames")
    dates, names = opens.index, opens.columns
    if (not isinstance(dates, pd.DatetimeIndex) or dates.hasnans or not dates.is_unique
            or not dates.is_monotonic_increasing or len(dates) == 0
            or not names.is_unique or len(names) == 0):
        raise ValueError("invalid ledger calendar or security IDs")
    if not (closes.index.equals(dates) and daily.index.equals(dates)
            and positions.index.equals(dates) and closes.columns.equals(names)
            and positions.columns.equals(names)):
        raise ValueError("ledger and prices must align exactly")
    # Check independently of replay, including unused/unheld prices: booleans
    # are not monetary observations despite Python treating True as 1.
    for panel in (opens, closes):
        for _, series in panel.items():
            if (pd.api.types.is_bool_dtype(series.dtype)
                    or (not pd.api.types.is_numeric_dtype(series.dtype)
                        and any(isinstance(x, (bool, np.bool_)) for x in series.array))):
                raise ValueError("ledger prices must not contain booleans")
            if (pd.api.types.is_complex_dtype(series.dtype)
                    or (not pd.api.types.is_numeric_dtype(series.dtype)
                        and any(isinstance(x, (complex, np.complexfloating)) for x in series.array))):
                raise ValueError("ledger prices must not contain complex values")
    if not {"cash", "receivables", "nav", "fees", "traded_notional"} <= set(daily.columns):
        raise ValueError("daily ledger fields missing")
    if not {"date", "id", "requested_shares", "filled_shares", "price", "fee", "status"} <= set(orders.columns):
        raise ValueError("order fields missing")
    if not {"date", "id", "kind", "shares_before", "shares_after", "cash_delta", "receivable_delta", "pay_date", "pay_available_at", "known_at", "value", "claim_kind", "payment_phase"} <= set(events.columns):
        raise ValueError("event fields missing")
    has_stock_events = events.kind.isin(["mixed_merger", "stock_merger", "stock_spinoff", "stock_delivery"]).any()
    if has_stock_events:
        if (not {"successor_id", "stock_ratio", "stock_available_at", "stock_receivable_delta", "source_id"} <= set(events.columns)
                or "stock_receivable_value" not in daily
                or not isinstance(stock_receivables, pd.DataFrame)
                or not stock_receivables.index.equals(dates)
                or not stock_receivables.columns.equals(names)):
            raise ValueError("mixed merger requires aligned stock receivable ledger and event fields")
    if not events.empty:
        if (dates.tz is None or not isinstance(session_open_at, pd.Series)
                or not session_open_at.index.equals(dates)
                or not isinstance(session_close_at, pd.Series)
                or not session_close_at.index.equals(dates)):
            raise ValueError("event ledger requires aligned timezone-aware opening and closing times")
        try:
            opening = pd.DatetimeIndex(session_open_at)
            closing = pd.DatetimeIndex(session_close_at)
        except (ValueError, TypeError) as exc:
            raise ValueError("invalid session times") from exc
        if opening.tz is None or opening.hasnans or not opening.is_unique or not opening.is_monotonic_increasing:
            raise ValueError("invalid session opening times")
        if closing.tz is None or closing.hasnans or not closing.is_unique or not closing.is_monotonic_increasing:
            raise ValueError("invalid session closing times")
        local = opening.tz_convert("America/New_York")
        local_close = closing.tz_convert("America/New_York")
        if any((a.date() != c.date() or (b != raw_close and b.date() != c.date())
                or a.hour != 9 or a.minute != 30
                or a.second or a.microsecond or a.nanosecond)
               for a, b, c, raw_close in zip(local, dates, local_close, closing)):
            raise ValueError("opening times must be the corresponding NYSE 09:30 sessions")
        if any(((a.hour, a.minute, a.second, a.microsecond, a.nanosecond)
                not in {(13, 0, 0, 0, 0), (16, 0, 0, 0, 0)})
               for a in local_close):
            raise ValueError("closing times must be corresponding NYSE 13:00 or 16:00 sessions")
        session_opens = pd.Series(opening, index=dates)
        session_closes = pd.Series(closing, index=dates)
    else:
        session_opens = None
        session_closes = None
    for table in (orders, events):
        if not table["date"].isin(dates).all() or not table["id"].isin(names).all():
            raise ValueError("ledger references unknown date or security")
    if orders.duplicated(["date", "id"]).any():
        raise ValueError("duplicate day orders")

    # A successor action can alter undelivered rights, even when this account
    # happened to hold no old shares. The replay has no rights-adjustment
    # model, so reject the entire effective-through-delivery session interval.
    # Check the complete event set up front: its input order must not determine
    # whether same-session actions are detected.
    for _, merger in events.loc[events.kind.isin(["mixed_merger", "stock_merger", "stock_spinoff"])].iterrows():
        successor = merger["successor_id"]
        try:
            available = pd.Timestamp(merger["stock_available_at"])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid stock availability") from exc
        if pd.isna(available) or available.tz is None:
            raise ValueError("invalid stock availability")
        delivery_days = dates[session_closes >= available]
        last_day = delivery_days[0] if len(delivery_days) else dates[-1]
        conflict = events[(events.id == successor) & (events.date >= merger["date"])
                          & (events.date <= last_day)
                          & ~events.kind.isin(["cash_payment", "stock_delivery"])]
        if not conflict.empty:
            raise ValueError("successor action before stock delivery is unsupported")

    cash, shares, claims = 1_000_000.0, {name: 0.0 for name in names}, []
    stock_claims = []
    terminated = set()
    for day in dates:
        day_events = events.loc[events["date"] == day]
        if any(kind in {"cash_payment", "stock_delivery"} and phase not in {"pre_open", "pre_close"}
               or kind not in {"cash_payment", "stock_delivery"} and not pd.isna(phase)
               for kind, phase in zip(day_events["kind"], day_events["payment_phase"])):
            raise ValueError("invalid event payment phase")
        post_close = day_events.loc[day_events["payment_phase"] == "pre_close"]
        day_events = day_events.loc[day_events["payment_phase"] != "pre_close"]
        seen_payment = False
        seen_actions, cancelled_ids = set(), set()
        for _, event in day_events.iterrows():
            name, kind = event["id"], event["kind"]
            before = shares[name]
            _equal_quantity(event["shares_before"], before, "event shares before")
            cash_delta = _number(event["cash_delta"], "event cash")
            receivable_delta = _number(event["receivable_delta"], "event receivable")
            if kind == "cash_payment":
                seen_payment = True
                matches = [i for i, (available, pay, sec, amount, source, known) in enumerate(claims)
                           if sec == name and source == event["claim_kind"]
                           and pay == event["pay_date"] and available == event["pay_available_at"]
                           and known == event["known_at"] and available <= session_opens.loc[day]
                           and isclose(amount, cash_delta, rel_tol=1e-10, abs_tol=1e-6)]
                if not matches:
                    raise ValueError("unmatched or premature payment")
                _, _, _, amount, _, _ = claims.pop(matches[0])
                _equal(receivable_delta, -amount, "paid receivable")
                cash += amount
            elif kind == "stock_delivery":
                seen_payment = True
                _equal(cash_delta, 0.0, "stock delivery cash")
                _equal(receivable_delta, 0.0, "stock delivery cash receivable")
                delta = _number(event["stock_receivable_delta"], "stock delivery quantity")
                matches = [i for i, (available, original, target, quantity, ratio, known) in enumerate(stock_claims)
                           if original == event["source_id"] and target == name == event["successor_id"]
                           and available == event["stock_available_at"] and known == event["known_at"]
                           and ratio == _number(event["stock_ratio"], "stock ratio")
                           and available <= session_opens.loc[day]
                           and quantity == -delta]
                if not matches:
                    raise ValueError("unmatched or premature stock delivery")
                _, _, _, quantity, _, _ = stock_claims.pop(matches[0])
                shares[name] += quantity
                cancelled_ids.add(name)
            elif kind in {"split", "cash_dividend", "cash_delisting", "mixed_merger", "stock_merger", "stock_spinoff"}:
                if seen_payment:
                    raise ValueError("corporate actions must precede payments")
                if name in terminated or name in seen_actions:
                    raise ValueError("duplicate action or action after delisting")
                seen_actions.add(name)
                known = pd.Timestamp(event["known_at"])
                if pd.isna(known) or known.tz is None or known > session_opens.loc[day]:
                    raise ValueError("action not known by session open")
                value = _number(event["value"], "event value")
                if value < 0 or (kind == "split" and value == 0):
                    raise ValueError("invalid event value")
                _equal(cash_delta, 0.0, "action cash")
                amount = 0.0 if kind in {"split", "stock_merger", "stock_spinoff"} else before * value
                _equal(receivable_delta, amount, "action receivable")
                if kind == "split":
                    if not pd.isna(event["pay_date"]) or not pd.isna(event["pay_available_at"]):
                        raise ValueError("split cannot have a cash payment")
                    shares[name] = before * value
                    cancelled_ids.add(name)
                elif kind in {"stock_merger", "stock_spinoff"}:
                    policy = event.get("entitlement_policy")
                    if (value != 0 or not pd.isna(event["pay_date"])
                            or not pd.isna(event["pay_available_at"])
                            or (kind == "stock_spinoff" and policy != "previous_close_no_due_bill")
                            or (kind == "stock_merger" and not pd.isna(policy))):
                        raise ValueError("unsupported stock-only entitlement or cash terms")
                    successor = event["successor_id"]
                    ratio = _number(event["stock_ratio"], "stock ratio")
                    delivery = pd.Timestamp(event["stock_available_at"])
                    if (successor not in shares or successor == name or successor in terminated
                            or ratio <= 0 or pd.isna(delivery) or delivery.tz is None
                            or delivery < session_opens.loc[day]):
                        raise ValueError("invalid stock spin-off consideration")
                    quantity = before * ratio
                    _equal_quantity(event["stock_receivable_delta"], quantity, "stock claim")
                    if quantity:
                        stock_claims.append((delivery, name, successor, quantity, ratio, known))
                    if kind == "stock_merger":
                        shares[name] = 0.0
                        terminated.add(name)
                        cancelled_ids.add(name)
                    if quantity:
                        cancelled_ids.add(successor)
                else:
                    pay = pd.Timestamp(event["pay_date"])
                    available = pd.Timestamp(event["pay_available_at"])
                    if (pd.isna(pay) or pay.tz is None or pd.isna(available) or available.tz is None
                            or pay.tz_convert("America/New_York") != pay.tz_convert("America/New_York").normalize()
                            or pay.tz_convert("America/New_York").date() < session_opens.loc[day].tz_convert("America/New_York").date()
                            or available.tz_convert("America/New_York").date() < pay.tz_convert("America/New_York").date()):
                        raise ValueError("invalid payment date")
                    if amount:
                        claims.append((available, pay, name, amount, kind, known))
                    if kind == "mixed_merger":
                        if not pd.isna(event.get("entitlement_policy")):
                            raise ValueError("mixed merger does not support entitlement policy")
                        successor = event["successor_id"]
                        ratio = _number(event["stock_ratio"], "stock ratio")
                        delivery = pd.Timestamp(event["stock_available_at"])
                        if (successor not in shares or successor == name or successor in terminated
                                or ratio <= 0 or value <= 0 or pd.isna(delivery) or delivery.tz is None
                                or delivery < session_opens.loc[day]):
                            raise ValueError("invalid mixed merger consideration")
                        quantity = before * ratio
                        _equal_quantity(event["stock_receivable_delta"], quantity, "stock claim")
                        if quantity:
                            stock_claims.append((delivery, name, successor, quantity, ratio, known))
                        if quantity:
                            cancelled_ids.add(successor)
                    if kind in {"cash_delisting", "mixed_merger"}:
                        shares[name] = 0.0
                        terminated.add(name)
                        cancelled_ids.add(name)
            else:
                raise ValueError("unsupported event kind")
            _equal_quantity(event["shares_after"], shares[name], "event shares after")
        if claims and any(available <= session_opens.loc[day] for available, _, _, _, _, _ in claims):
            raise ValueError("payment missing on due session")
        if stock_claims and any(available <= session_opens.loc[day] for available, _, _, _, _, _ in stock_claims):
            raise ValueError("stock delivery missing on due session")

        total_fee = total_notional = 0.0
        seen_buy = False
        for _, order in orders.loc[orders["date"] == day].iterrows():
            name = order["id"]
            requested = _number(order["requested_shares"], "requested shares")
            filled = _number(order["filled_shares"], "filled shares")
            fee = _number(order["fee"], "order fee")
            if fee < 0:
                raise ValueError("negative order fee")
            if (requested == 0 or abs(filled) > abs(requested)
                    or (filled != 0 and (filled < 0) != (requested < 0))):
                raise ValueError("invalid fill quantity")
            if name in cancelled_ids:
                if order["status"] != "cancelled_event" or filled != 0:
                    raise ValueError("affected event order must be cancelled")
            elif order["status"] == "cancelled_event":
                raise ValueError("cancelled order has no corresponding event")
            if name in terminated and filled != 0:
                raise ValueError("fill after delisting")
            if order["status"] != "cancelled_event":
                if requested > 0:
                    seen_buy = True
                elif seen_buy:
                    raise ValueError("sells must precede buys")
            if filled != 0:
                price = _number(order["price"], "fill price")
                source_open = _number(opens.at[day, name], "open price")
                if price <= 0 or source_open <= 0:
                    raise ValueError("nonpositive fill price")
                # Both a relative price check and a bounded USD notional
                # difference are required: an absolute per-share tolerance
                # is unsafe for low-priced, high-share-count orders.
                if (not isclose(price, source_open, rel_tol=1e-10, abs_tol=0.0)
                        or abs(price - source_open) * abs(filled) > 1e-6):
                    raise ValueError("ledger mismatch: fill versus open")
                notional = abs(filled) * price
                if _fee_rate == 0.0:
                    if fee != 0.0:
                        raise ValueError("zero-fee counterfactual requires exactly zero order fees")
                else:
                    expected_fee = notional * _fee_rate
                    if not isfinite(notional) or not isfinite(expected_fee) or notional <= 0 or expected_fee <= 0 or fee <= 0:
                        raise ValueError("frozen 10bp fill requires a representable positive fee")
                    # An absolute dollar tolerance can accept an arbitrarily
                    # wrong rate on a small but nonzero executed order.
                    if not isclose(fee, expected_fee, rel_tol=1e-10, abs_tol=0.0):
                        raise ValueError("ledger mismatch: order fee")
                cash -= filled * price + fee
                shares[name] += filled
                if cash < -1e-6 or shares[name] < 0:
                    raise ValueError("negative cash or short position after fill")
                total_notional += notional
                total_fee += fee
            else:
                if fee != 0:
                    raise ValueError("zero-fill fee must be exactly zero")
            expected_status = ("unfilled" if filled == 0 else
                               "filled" if filled == requested else "partial")
            if order["status"] not in {expected_status, "cancelled_event"}:
                raise ValueError("order status inconsistent with fill")
            if order["status"] == "cancelled_event" and filled != 0:
                raise ValueError("cancelled event order has a fill")
        if cash < -1e-6 or any(qty < 0 for qty in shares.values()):
            raise ValueError("negative cash or short position")
        for _, event in post_close.iterrows():
            name = event["id"]
            _equal_quantity(event["shares_before"], shares[name], "payment shares before")
            if event["kind"] == "stock_delivery":
                _equal(event["cash_delta"], 0.0, "stock delivery cash")
                _equal(event["receivable_delta"], 0.0, "stock delivery cash receivable")
                delta = _number(event["stock_receivable_delta"], "stock delivery quantity")
                matches = [i for i, (available, original, target, quantity, ratio, known) in enumerate(stock_claims)
                           if original == event["source_id"] and target == name == event["successor_id"]
                           and available == event["stock_available_at"] and known == event["known_at"]
                           and ratio == _number(event["stock_ratio"], "stock ratio")
                           and session_opens.loc[day] < available <= session_closes.loc[day]
                           and quantity == -delta]
                if not matches:
                    raise ValueError("unmatched or premature closing stock delivery")
                _, _, _, quantity, _, _ = stock_claims.pop(matches[0])
                shares[name] += quantity
                _equal_quantity(event["shares_after"], shares[name], "stock delivery shares after")
                continue
            _equal_quantity(event["shares_after"], shares[name], "payment shares after")
            amount_paid = _number(event["cash_delta"], "payment cash")
            matches = [i for i, (available, pay, sec, amount, source, known) in enumerate(claims)
                       if sec == name and source == event["claim_kind"] and pay == event["pay_date"]
                       and available == event["pay_available_at"] and known == event["known_at"]
                       and session_opens.loc[day] < available <= session_closes.loc[day]
                       and isclose(amount, amount_paid, rel_tol=1e-10, abs_tol=1e-6)]
            if not matches:
                raise ValueError("unmatched or premature closing payment")
            _, _, _, amount, _, _ = claims.pop(matches[0])
            _equal(event["receivable_delta"], -amount, "paid receivable")
            cash += amount
        if claims and any(available <= session_closes.loc[day] for available, _, _, _, _, _ in claims):
            raise ValueError("payment missing at session close")
        if stock_claims and any(available <= session_closes.loc[day] for available, _, _, _, _, _ in stock_claims):
            raise ValueError("stock delivery missing at session close")
        for name in names:
            recorded = _number(positions.at[day, name], "position")
            expected = shares[name]
            _equal_quantity(recorded, expected, "position")
        receivable = sum(amount for _, _, _, amount, _, _ in claims)
        marked = 0.0
        for name, qty in shares.items():
            if qty > 0:
                close = _number(closes.at[day, name], "held close")
                if close <= 0:
                    raise ValueError("nonpositive held close")
                marked += qty * close
        stock_qty = {name: 0.0 for name in names}
        for _, _, target, quantity, _, _ in stock_claims:
            stock_qty[target] += quantity
        stock_mark = 0.0
        for name, qty in stock_qty.items():
            if stock_receivables is not None:
                recorded = _number(stock_receivables.at[day, name], "stock receivable quantity")
                _equal_quantity(recorded, qty, "stock receivable quantity")
            if qty:
                close = _number(closes.at[day, name], "stock receivable close")
                if close <= 0:
                    raise ValueError("nonpositive stock receivable close")
                stock_mark += qty * close
        if "stock_receivable_value" in daily:
            _equal(daily.at[day, "stock_receivable_value"], stock_mark, "stock receivable value")
        if _fee_rate == 0.0 and _number(daily.at[day, "fees"], "daily fees") != 0.0:
            raise ValueError("zero-fee counterfactual requires exactly zero daily fees")
        for label, expected in (("cash", cash), ("receivables", receivable),
                                ("nav", cash + receivable + stock_mark + marked),
                                ("fees", total_fee), ("traded_notional", total_notional)):
            _equal(daily.at[day, label], expected, label)
    return {"arithmetic": "pass", "sessions": len(dates),
            "source_completeness": "unknown", "execution_realism": "unknown"}


def audit_ledger(daily, positions, orders, events, opens, closes, session_open_at=None, session_close_at=None,
                 stock_receivables=None):
    """Independently reconstruct the frozen 10bp account, as before."""
    return _audit_ledger(daily, positions, orders, events, opens, closes, session_open_at, session_close_at,
                         stock_receivables, _fee_rate=0.001)


def audit_zero_fee_ledger(daily, positions, orders, events, opens, closes, session_open_at=None, session_close_at=None,
                          stock_receivables=None):
    """Independently reconstruct a fixed zero-fee hypothetical ledger."""
    result = _audit_ledger(daily, positions, orders, events, opens, closes, session_open_at, session_close_at,
                           stock_receivables, _fee_rate=0.0)
    return {**result, "cost_scenario": "zero_fee_counterfactual"}
