"""Independent reconstruction of frozen monthly signals and day orders.

This is an arithmetic conformance check, not proof of PIT source completeness,
calendar completeness, broker fills, or action completeness. It deliberately
does not import the strategy, membership or replay implementations. A separate
cash/position/event ledger audit is required before accepting its inputs.
"""

from math import floor, isclose, isfinite, sqrt

import numpy as np
import pandas as pd


def _num(value):
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating)):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if isfinite(n) else None


def _close(actual, expected, label, *, atol=1e-7):
    n = _num(actual)
    if n is None or not isclose(n, expected, rel_tol=1e-10, abs_tol=atol):
        raise ValueError(f"strategy audit mismatch: {label}")


def _audit_strategy(
    adjusted_close, raw_open, raw_close, membership, known_at, scores,
    daily, positions, orders, selections, events, actions, *, benchmark=False, stock_receivables=None,
    _order_only=False, _fee_rate,
):
    """Recompute signals, selection, order requests, fills and fees.

    Calendar rows are assumed to be complete session-close timestamps; callers
    must verify the calendar independently. ``actions`` is a DataFrame of
    original effective-date, id and kind records; it is not proof that all
    historical actions are present. Events and account cash/positions must
    separately pass the independent ledger/action completeness checks.
    """
    if type(_fee_rate) is not float or _fee_rate not in (0.0, 0.001):
        raise ValueError("only frozen 10bp or zero-fee diagnostic scenarios are supported")
    frames = (adjusted_close, raw_open, raw_close, membership, known_at, scores, positions)
    if any(not isinstance(x, pd.DataFrame) for x in frames):
        raise ValueError("all panels must be DataFrames")
    idx, ids = adjusted_close.index, adjusted_close.columns
    if (not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or idx.hasnans
            or not idx.is_unique or not idx.is_monotonic_increasing or len(idx) < 2
            or not ids.is_unique or not len(ids) or any(not isinstance(x, str) or not x for x in ids)):
        raise ValueError("invalid session calendar or permanent identifiers")
    if len(set(idx.tz_convert("America/New_York").date)) != len(idx):
        raise ValueError("multiple bars for one local session")
    if any(not x.index.equals(idx) or not x.columns.equals(ids) for x in frames[1:]):
        raise ValueError("panels must have identical sessions and identifiers")
    if not isinstance(daily, pd.DataFrame) or not daily.index.equals(idx) or not {"cash", "nav"} <= set(daily):
        raise ValueError("daily account must align and contain cash and NAV")
    if not isinstance(selections, dict) or not isinstance(benchmark, bool) or not isinstance(_order_only, bool):
        raise ValueError("selections and benchmark must be explicit")
    if not isinstance(orders, pd.DataFrame) or not {"date", "id", "requested_shares", "filled_shares", "price", "fee", "status"} <= set(orders):
        raise ValueError("order fields missing")
    event_fields = {"date", "id", "kind", "cash_delta", "payment_phase", "value", "known_at", "pay_date", "pay_available_at"}
    if not isinstance(events, pd.DataFrame) or not event_fields <= set(events):
        raise ValueError("event fields missing")
    action_fields = {"effective_date", "id", "kind", "value", "known_at", "pay_date", "pay_available_at", "currency"}
    if not isinstance(actions, pd.DataFrame) or not action_fields <= set(actions):
        raise ValueError("original action records required")
    if not all(pd.api.types.is_bool_dtype(dtype) for dtype in membership.dtypes):
        raise ValueError("membership must use boolean dtype")
    # Deliberately independent of the replay's price-type validator.
    for panel in (adjusted_close, raw_open, raw_close):
        for _, series in panel.items():
            if (pd.api.types.is_bool_dtype(series.dtype)
                    or (not pd.api.types.is_numeric_dtype(series.dtype)
                        and any(isinstance(x, (bool, np.bool_)) for x in series.array))):
                raise ValueError("strategy prices must not contain booleans")
            if (pd.api.types.is_complex_dtype(series.dtype)
                    or (not pd.api.types.is_numeric_dtype(series.dtype)
                        and any(isinstance(x, (complex, np.complexfloating)) for x in series.array))):
                raise ValueError("strategy prices must not contain complex values")
    for panel in (raw_open, raw_close):
        try:
            values = panel.to_numpy(dtype=float, na_value=np.nan)
        except (TypeError, ValueError) as exc:
            raise ValueError("raw prices must be numeric") from exc
        if np.isinf(values).any() or (values[np.isfinite(values)] <= 0).any():
            raise ValueError("raw prices must be positive finite or missing")
    if (not orders["date"].isin(idx).all() or not orders["id"].isin(ids).all()
            or orders.duplicated(["date", "id"]).any()):
        raise ValueError("invalid or duplicate order")
    if (not actions["effective_date"].isin(idx).all() or not actions["id"].isin(ids).all()
            or actions.duplicated(["effective_date", "id"]).any()
            or not actions["kind"].isin(["split", "cash_dividend", "cash_delisting", "mixed_merger", "stock_merger", "stock_spinoff"]).all()
            or not actions["currency"].eq("USD").all()):
        raise ValueError("invalid, duplicated or unsupported action")
    has_stock_action = actions.kind.isin(["mixed_merger", "stock_merger", "stock_spinoff"]).any()
    if has_stock_action and (not {"successor_id", "stock_ratio", "stock_available_at"} <= set(actions)
                      or not {"successor_id", "stock_ratio", "stock_available_at", "source_id"} <= set(events)
                      or not isinstance(stock_receivables, pd.DataFrame)
                      or not stock_receivables.index.equals(idx) or not stock_receivables.columns.equals(ids)):
        raise ValueError("mixed merger requires aligned stock-claim and original action fields")
    action_events = events[~events.kind.isin(["cash_payment", "stock_delivery"])]
    expected_actions = {(r.effective_date, r.id): r for r in actions.itertuples(index=False)}
    observed_actions = {(r.date, r.id): r for r in action_events.itertuples(index=False)}
    if len(observed_actions) != len(action_events) or set(observed_actions) != set(expected_actions):
        raise ValueError("strategy audit mismatch: missing or extra source action")
    for key, expected_action in expected_actions.items():
        event = observed_actions[key]
        if event.kind != expected_action.kind:
            raise ValueError("strategy audit mismatch: action kind")
        value = _num(expected_action.value)
        if value is None:
            raise ValueError("invalid action value")
        # Both fields are copied from the source action; they are not the
        # result of separate computations. A per-share absolute tolerance can
        # hide an arbitrarily large cash or split entitlement discrepancy.
        if _num(event.value) != value:
            raise ValueError(f"strategy audit mismatch: action value {key}")
        if event.kind in {"mixed_merger", "stock_merger", "stock_spinoff"}:
            if event.successor_id != expected_action.successor_id:
                raise ValueError("strategy audit mismatch: successor ID")
            ratio = _num(expected_action.stock_ratio)
            if ratio is None or ratio <= 0:
                raise ValueError("invalid source stock ratio")
            if _num(event.stock_ratio) != ratio:
                raise ValueError(f"strategy audit mismatch: stock ratio {key}")
            if (pd.isna(event.stock_available_at) or pd.isna(expected_action.stock_available_at)
                    or pd.Timestamp(event.stock_available_at) != pd.Timestamp(expected_action.stock_available_at)):
                raise ValueError("strategy audit mismatch: stock availability")
            if event.kind == "stock_spinoff":
                if ("entitlement_policy" not in actions.columns or "entitlement_policy" not in events.columns
                        or expected_action.entitlement_policy != "previous_close_no_due_bill"
                        or event.entitlement_policy != expected_action.entitlement_policy
                        or value != 0):
                    raise ValueError("unsupported stock spin-off entitlement or cash terms")
            if event.kind == "stock_merger":
                if (value != 0 or not pd.isna(getattr(expected_action, "entitlement_policy", None))
                        or not pd.isna(getattr(event, "entitlement_policy", None))
                        or not pd.isna(expected_action.pay_date) or not pd.isna(expected_action.pay_available_at)):
                    raise ValueError("unsupported stock merger entitlement or cash terms")
            if event.kind == "mixed_merger" and (
                    not pd.isna(getattr(expected_action, "entitlement_policy", None))
                    or not pd.isna(getattr(event, "entitlement_policy", None))):
                raise ValueError("mixed merger does not support entitlement policy")
        for field in ("known_at", "pay_date", "pay_available_at"):
            source_value, ledger_value = getattr(expected_action, field), getattr(event, field)
            if pd.isna(source_value) and pd.isna(ledger_value):
                continue
            if pd.isna(source_value) or pd.isna(ledger_value) or pd.Timestamp(source_value) != pd.Timestamp(ledger_value):
                raise ValueError(f"strategy audit mismatch: action {field} {key}")

    local = idx.tz_convert("America/New_York")
    signal_indexes = [i for i in range(len(idx) - 1)
                      if 2005 <= local[i].year <= 2025
                      and (local[i].year, local[i].month) != (local[i + 1].year, local[i + 1].month)]
    signal_dates = {idx[i] for i in signal_indexes}
    if set(selections) != signal_dates:
        raise ValueError("strategy audit mismatch: missing or extra signal selection")
    expected_orders = {}
    tested = 0
    selected_dates = 0
    for i in signal_indexes:
        now, execute = idx[i], idx[i + 1]
        raw = {}
        if not _order_only and i >= 252:
            for name in ids:
                member, known = membership.at[now, name], known_at.at[now, name]
                if pd.isna(member) or pd.isna(known):
                    continue
                try:
                    availability = pd.Timestamp(known)
                except (ValueError, TypeError, OverflowError) as exc:
                    raise ValueError("invalid membership availability") from exc
                if pd.isna(availability) or availability.tzinfo is None:
                    raise ValueError("membership timestamps must be timezone-aware")
                if availability > now:
                    continue
                if not member:
                    continue
                current = _num(adjusted_close.at[now, name])
                recent = _num(adjusted_close.iloc[i - 21][name])
                old = _num(adjusted_close.iloc[i - 252][name])
                if current is None or recent is None or old is None or min(current, recent, old) <= 0:
                    continue
                value = recent / old - 1.0
                if isfinite(value):
                    raw[name] = value
        if _order_only:
            # The separate version-aware signal audit is responsible for the
            # numeric score; this branch reconstructs eligibility and orders
            # conditional on those supplied scores and proves no signal source.
            calculated = {}
            for name in ids:
                observed = scores.at[now, name]
                if pd.isna(observed):
                    continue
                value = _num(observed)
                member, known = membership.at[now, name], known_at.at[now, name]
                if value is None or pd.isna(member) or not member or pd.isna(known):
                    raise ValueError("order audit mismatch: score for ineligible or invalid security")
                try:
                    known = pd.Timestamp(known)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("invalid membership availability") from exc
                if pd.isna(known) or known.tz is None or known > now:
                    raise ValueError("order audit mismatch: membership not known by signal")
                calculated[name] = value
        else:
            # Independent arithmetic: sample standard deviation and z-score.
            avg = sum(raw.values()) / len(raw) if raw else 0.0
            try:
                variance = sum((x - avg) ** 2 for x in raw.values()) / (len(raw) - 1) if len(raw) > 1 else 0.0
            except OverflowError:
                # Python float exponentiation can raise where vectorised arithmetic
                # returns infinity; either means the z-score is not computable.
                variance = float("inf")
            sigma = sqrt(variance) if isfinite(variance) and variance > 0 else 0.0
            calculated = {name: (value - avg) / sigma for name, value in raw.items()} if sigma else {}
            for name in ids:
                observed = scores.at[now, name]
                if name in calculated:
                    _close(observed, calculated[name], f"signal score {now} {name}", atol=1e-9)
                elif not pd.isna(observed):
                    raise ValueError("strategy audit mismatch: unexpected signal score")
        rank = sorted(calculated, key=lambda name: (-calculated[name], name))
        chosen = None
        if len(rank) >= 2 and len(set(calculated.values())) >= 2:
            size = len(rank) if benchmark else max(1, floor(len(rank) * .1))
            chosen = tuple(rank[:size])
        if selections[now] != chosen:
            raise ValueError(f"strategy audit mismatch: selection {now}")
        tested += 1
        if chosen is None:
            continue
        selected_dates += 1
        nav = _num(daily.at[now, "nav"])
        cash = _num(daily.at[now, "cash"])
        if nav is None or cash is None or nav < 0 or cash < 0:
            raise ValueError("invalid prior-close cash or NAV")
        target = {}
        for name in chosen:
            close = _num(raw_close.at[now, name])
            if close is None or close <= 0:
                raise ValueError("missing selected signal-close raw price")
            claim = _num(stock_receivables.at[now, name]) if stock_receivables is not None else 0.0
            if claim is None or claim < 0:
                raise ValueError("invalid undelivered stock claim")
            target[name] = max(0.0, (nav / len(chosen)) / close - claim)
        held = {}
        for name in ids:
            q = _num(positions.at[now, name])
            if q is None or q < 0:
                raise ValueError("invalid prior-close position")
            held[name] = q
        changes = {name: target.get(name, 0.0) - held[name] for name in ids}
        cancelled = set(actions.loc[(actions.effective_date == execute)
                                     & actions.kind.isin(["split", "cash_delisting", "mixed_merger", "stock_merger"]), "id"])
        if has_stock_action:
            for action in actions.loc[(actions.effective_date == execute)
                                       & actions.kind.isin(["mixed_merger", "stock_merger", "stock_spinoff"])].itertuples():
                if held[action.id] > 0:
                    cancelled.add(action.successor_id)
            cancelled |= set(events.loc[(events.date == execute) & events.kind.eq("stock_delivery")
                                         & events.payment_phase.eq("pre_open"), "id"])
        # Cash claims settling before the open are independently rechecked by
        # the ledger auditor; this component consumes their recorded amounts.
        pay = events[(events.date == execute) & (events.kind == "cash_payment")
                     & (events.payment_phase == "pre_open")]
        for amount in pay.cash_delta:
            amount = _num(amount)
            if amount is None or amount < 0:
                raise ValueError("invalid pre-open settlement")
            cash += amount
        costs = 0.0
        for name, request in changes.items():
            if request == 0 or name in cancelled:
                continue
            price = _num(raw_open.at[execute, name])
            if price is not None and price <= 0:
                raise ValueError("invalid open price")
            if request < 0 and price is not None:
                cash += -request * price * (1 - _fee_rate)
            if request > 0 and price is not None:
                costs += request * price * (1 + _fee_rate)
        buy_fraction = min(1.0, max(0.0, cash) / costs) if costs else 0.0
        for name, request in changes.items():
            if request == 0:
                continue
            if name in cancelled:
                expected_orders[(execute, name)] = (request, 0.0, None, 0.0, "cancelled_event")
                continue
            price = _num(raw_open.at[execute, name])
            fill = 0.0 if price is None else request if request < 0 else request * buy_fraction
            fee = abs(fill) * price * _fee_rate if price is not None else 0.0
            status = "unfilled" if fill == 0 else ("filled" if fill == request else "partial")
            expected_orders[(execute, name)] = (request, fill, price, fee, status)
    actual = {(row.date, row.id): row for row in orders.itertuples(index=False)}
    if set(actual) != set(expected_orders):
        raise ValueError("strategy audit mismatch: missing, extra or mistimed order")
    for _, day_orders in orders.groupby("date", sort=False):
        seen_buy = False
        for row in day_orders.itertuples(index=False):
            if row.status == "cancelled_event":
                continue
            if row.requested_shares > 0:
                seen_buy = True
            elif row.requested_shares < 0 and seen_buy:
                raise ValueError("strategy audit mismatch: sells must precede buys")
    for key, (request, fill, price, fee, status) in expected_orders.items():
        order = actual[key]
        actual_request = _num(order.requested_shares)
        _close(actual_request, request, f"requested shares {key}", atol=0)
        # The request and independently reconstructed quantity can differ in
        # floating-point rounding. Bound any such discrepancy in dollars,
        # including cancelled orders which have no execution price.
        previous = idx[idx.get_loc(key[0]) - 1]
        request_mark = _num(raw_close.at[previous, key[1]])
        if (request_mark is None or request_mark <= 0
                or abs(actual_request - request) * request_mark > 1e-6):
            raise ValueError(f"strategy audit mismatch: requested shares marked notional {key}")
        actual_fill, actual_fee = _num(order.filled_shares), _num(order.fee)
        if (actual_fill is None or (fill == 0.0 and actual_fill != 0.0)
                or (actual_fill != 0 and (actual_fill < 0) != (actual_request < 0))
                or abs(actual_fill) > abs(actual_request)):
            raise ValueError(f"strategy audit mismatch: filled shares {key}")
        if (actual_fee is None or actual_fee < 0 or (actual_fill == 0.0 and actual_fee != 0.0)
                or (_fee_rate == 0.0 and actual_fee != 0.0)):
            raise ValueError(f"strategy audit mismatch: order fee {key}")
        if _fee_rate == 0.001 and actual_fill != 0.0:
            expected_notional = abs(actual_fill) * price if price is not None else 0.0
            expected_fee = expected_notional * _fee_rate
            if (not isfinite(expected_notional) or not isfinite(expected_fee)
                    or expected_notional <= 0.0 or expected_fee <= 0.0 or actual_fee <= 0.0):
                raise ValueError(f"strategy audit mismatch: representable positive 10bp order fee {key}")
        _close(order.filled_shares, fill, f"filled shares {key}", atol=0)
        _close(order.fee, fee, f"order fee {key}", atol=0.0)
        if abs(actual_fee - fee) > 1e-6:
            raise ValueError(f"strategy audit mismatch: order fee marked notional {key}")
        if price is None:
            if not pd.isna(order.price):
                raise ValueError("strategy audit mismatch: unpriced order")
        else:
            if abs(actual_fill - fill) * price > 1e-6:
                raise ValueError(f"strategy audit mismatch: filled shares marked notional {key}")
            _close(order.price, price, f"execution price {key}", atol=0)
            actual_price = _num(order.price)
            if abs(actual_price - price) * abs(actual_fill) > 1e-6:
                raise ValueError(f"strategy audit mismatch: execution price marked notional {key}")
        # Status describes this reported order's actual fill. Reconstructed
        # buy sums can differ by one ULP due to independent iteration order;
        # the dollar-bounded fill check above detects substantive differences.
        actual_status = ("cancelled_event" if status == "cancelled_event" and actual_fill == 0 else
                         "unfilled" if actual_fill == 0 else
                         "filled" if actual_fill == actual_request else "partial")
        if order.status != actual_status:
            raise ValueError("strategy audit mismatch: order status")
    result = {"strategy_conformance": "pass" if selected_dates else "unknown",
            "signal_dates": tested, "selected_signal_dates": selected_dates,
            "signal_coverage": "provided_calendar_only",
            "orders_checked": len(actual), "source_completeness": "unknown",
            "calendar_completeness": "unknown", "ledger_arithmetic": "requires_separate_audit",
            "fill_realism": "unknown"}
    if _order_only:
        result["order_conformance_given_scores"] = result.pop("strategy_conformance")
        result["signal_conformance"] = "requires_separate_audit"
    return result


def audit_strategy(
    adjusted_close, raw_open, raw_close, membership, known_at, scores,
    daily, positions, orders, selections, events, actions, *, benchmark=False, stock_receivables=None,
    _order_only=False,
):
    """Independently reconstruct the frozen 10bp strategy, as before."""
    return _audit_strategy(adjusted_close, raw_open, raw_close, membership, known_at, scores,
                           daily, positions, orders, selections, events, actions, benchmark=benchmark,
                           stock_receivables=stock_receivables, _order_only=_order_only, _fee_rate=0.001)


def _audit_orders_from_scores(raw_open, raw_close, membership, known_at, scores,
                              daily, positions, orders, selections, events, actions, *,
                              benchmark=False, stock_receivables=None, _fee_rate):
    """Reconstruct orders conditional on scores; never certify those scores.

    Callers must separately validate their score source and the account ledger.
    No single static adjusted-price panel can stand in for multiple as-of
    vintages; raw close is used solely for validation and order sizing here.
    """
    if not isinstance(scores, pd.DataFrame) or not isinstance(scores.index, pd.DatetimeIndex) or scores.index.tz is None:
        raise ValueError("order-only scores must be on timezone-aware session closes")
    idx = scores.index
    local = idx.tz_convert("America/New_York")
    valid = {idx[i] for i in range(len(idx) - 1) if 2005 <= local[i].year <= 2025
             and (local[i].year, local[i].month) != (local[i + 1].year, local[i + 1].month)}
    if scores.loc[~scores.index.isin(valid)].notna().to_numpy().any():
        raise ValueError("order-only scores must be missing outside frozen monthly signals")
    return _audit_strategy(raw_close, raw_open, raw_close, membership, known_at, scores,
                           daily, positions, orders, selections, events, actions,
                           benchmark=benchmark, stock_receivables=stock_receivables,
                           _order_only=True, _fee_rate=_fee_rate)


def audit_orders_from_scores(raw_open, raw_close, membership, known_at, scores,
                             daily, positions, orders, selections, events, actions, *,
                             benchmark=False, stock_receivables=None):
    """Reconstruct frozen 10bp orders conditional on separately checked scores."""
    return _audit_orders_from_scores(raw_open, raw_close, membership, known_at, scores,
                                     daily, positions, orders, selections, events, actions,
                                     benchmark=benchmark, stock_receivables=stock_receivables, _fee_rate=0.001)


def audit_zero_fee_orders_from_scores(raw_open, raw_close, membership, known_at, scores,
                                      daily, positions, orders, selections, events, actions, *,
                                      benchmark=False, stock_receivables=None):
    """Reconstruct zero-fee hypothetical orders conditional on separately checked scores."""
    result = _audit_orders_from_scores(raw_open, raw_close, membership, known_at, scores,
                                       daily, positions, orders, selections, events, actions,
                                       benchmark=benchmark, stock_receivables=stock_receivables, _fee_rate=0.0)
    return {**result, "cost_scenario": "zero_fee_counterfactual"}
