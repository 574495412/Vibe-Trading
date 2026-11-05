"""Research cash account with a deliberately limited corporate-action model.

The caller must attest complete event coverage. USD cash dividends, splits,
cash-only delistings, limited cash-plus-stock and stock-only mergers and a restricted
stock spin-off are supported;
other distributions, taxes and actions must not be silently omitted. This is not a broker
simulator and cannot verify event coverage, temporal availability or liquidity.
"""

from dataclasses import dataclass
from math import floor

import numpy as np
import pandas as pd

from research.high_quality_factors.price_types import reject_invalid_price_types

INITIAL_CASH = 1_000_000.0
FEE_RATE = 0.001


@dataclass
class Replay:
    daily: pd.DataFrame
    positions: pd.DataFrame
    orders: pd.DataFrame
    selections: dict[pd.Timestamp, tuple[str, ...] | None]
    events: pd.DataFrame
    stock_receivables: pd.DataFrame


@dataclass
class ZeroFeeReplay(Replay):
    """A separately calculated zero-fee hypothetical, never the 10bp account."""

    @property
    def cost_scenario(self):
        return "zero_fee_counterfactual"


@dataclass(frozen=True)
class CorporateAction:
    """One event known no later than its effective session.

    ``value`` is new shares per old share for a split, or USD per held share
    for a dividend or cash delisting. Cash actions require both ``pay_date``
    and timezone-aware ``pay_available_at``. Funds become cash before opening
    trades if available by the open, or before the daily mark if they become
    available during that session; later payments await the next open.
    ``known_at`` and availability must be known instants, never inferred from
    an effective or payment date. ``pay_date`` is a date label represented by
    midnight America/New_York (or that same instant in another timezone),
    independent of whether the session index contains midnight or close times.
    For ``mixed_merger``, ``value`` is USD per surrendered share;
    ``successor_id`` is a different permanent security ID, ``stock_ratio`` is
    delivered successor shares per surrendered share, and ``stock_available_at``
    is the actual timezone-aware instant at which those shares are sellable.
    Fractional shares are retained as shares; cash-in-lieu, elections, taxes,
    delayed/conditional adjustments and mergers with unresolved entitlements
    are unsupported and must not be passed as this fixed-ratio action.
    For ``stock_merger``, the same fixed-ratio stock terms apply but ``value``
    must be zero and no cash payment fields may be supplied.
    For ``stock_spinoff`` the effective session is a separately verified
    ex-entitlement session, not the record or distribution date. ``value``
    must be zero, and the caller must expressly set ``entitlement_policy`` to
    ``previous_close_no_due_bill`` after verifying that preceding-close shares
    have unconditional entitlement without a due-bill transfer mechanism.
    The caller must supply a distinct child security, fixed positive child
    shares per parent share, and actual child availability. The parent remains
    held. Fractional cash-in-lieu, withholding, elections, conditional rights,
    due bills, and unsupported tax or settlement rules are not modelled.
    Event coverage, event-time availability and permanent IDs remain the
    caller's responsibility.
    """

    id: str
    kind: str
    effective_date: pd.Timestamp
    known_at: pd.Timestamp
    value: float
    pay_date: pd.Timestamp | None = None
    currency: str = "USD"
    pay_available_at: pd.Timestamp | None = None
    successor_id: str | None = None
    stock_ratio: float | None = None
    stock_available_at: pd.Timestamp | None = None
    entitlement_policy: str | None = None


def _replay_cash_account(
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    scores: pd.DataFrame,
    eligible: pd.DataFrame,
    signal_dates: list[pd.Timestamp],
    *,
    confirmed_no_corporate_actions_or_delistings: bool = False,
    benchmark: bool = False,
    corporate_actions: list[CorporateAction] | None = None,
    confirmed_complete_corporate_actions: bool = False,
    session_open_at: pd.Series | None = None,
    session_close_at: pd.Series | None = None,
    _fee_rate: float,
) -> Replay:
    """Replay fractional-share USD cash holdings on completed daily bars.

    Scores and eligibility are read only at each supplied month-end signal
    close. Top 10% (floor, minimum one; descending score then ID) are selected;
    the benchmark holds every eligible name with a finite score. If fewer than
    two names have scores or scores are constant, no rebalance is submitted.
    Orders are
    submitted at the following bar's open; sells precede buys and available
    cash is allocated proportionally across executable buys. Share targets use
    signal-close equity and signal-close prices; overnight price moves mean
    realized weights can differ. A missing open creates an unfilled order.
    Cash limits buys, including the selected fixed scenario fee, and any
    shortfall is reported as partial/unfilled. Orders expire after that open.
    Held positions must have a valid close every day or the run fails.

    A split, cash-only delisting or merger cancels the affected pending day order;
    other orders continue. An ex-date dividend credits a receivable based on
    shares held at the preceding close. Cash dividends and delistings settle on
    the next opening or closing event no earlier than the cash availability
    instant, with receivables included in NAV but not spendable until then.
    A merger replaces the old position with separately unsettled cash
    and stock claims; undelivered stock cannot be sold, requires a positive
    successor close for daily valuation, and offsets new target exposure. A
    positive stock claim cancels an existing successor order; with no old
    shares, no claim exists and that order continues.
    A stock spin-off leaves the parent shares held and credits child shares as
    undelivered stock claims at the verified ex-entitlement session. A child
    pending day order is cancelled conservatively if a positive
    entitlement arises. Parent orders may execute after the entitlement is
    fixed at the session open. No parent holding means no new child claim and
    does not by itself change a child order.
    Events are processed before opening orders; unsupported or ambiguous
    events must be represented upstream and cause rejection.

    All frames must share an identical sorted session calendar and permanent
    string IDs. Inputs are raw tradable USD prices, except scores may be
    calculated separately from adjusted prices. Signal dates must precede a
    bar in the next calendar month, proving month-end on the supplied calendar.
    Event runs require a timezone-aware session index and a fully aligned
    ``session_open_at`` and ``session_close_at`` series of actual US/Eastern
    opening and closing instants (09:30 open, 13:00 or 16:00 close). The caller
    can supply ``session_close_at`` without events to disambiguate actual
    close instants that happen to be midnight in the index timezone from
    midnight session-date labels. Without it, an all-midnight index uses the
    existing session-date-label convention. The caller
    must independently verify the calendar and early closes. The caller also
    must independently verify that its inputs are
    complete and point-in-time. Fractional shares, unlimited opening liquidity,
    absence of cash interest and order expiry are explicit simplifications.
    """
    if type(_fee_rate) is not float or _fee_rate not in (0.0, 0.001):
        raise ValueError("only the frozen 10bp or zero-fee diagnostic scenario is supported")
    if corporate_actions is None:
        if confirmed_no_corporate_actions_or_delistings is not True:
            raise ValueError("corporate-action and delisting coverage not established; fail closed")
        corporate_actions = []
    elif (confirmed_complete_corporate_actions is not True
          or confirmed_no_corporate_actions_or_delistings is not False):
        raise ValueError("complete corporate-action coverage must be explicitly confirmed")
    if not isinstance(benchmark, bool):
        raise ValueError("benchmark must be a boolean")
    frames = (opens, closes, scores, eligible)
    if any(not isinstance(frame, pd.DataFrame) for frame in frames):
        raise ValueError("all inputs must be DataFrames")
    idx, ids = opens.index, opens.columns
    if not isinstance(idx, pd.DatetimeIndex) or idx.hasnans or not idx.is_unique or not idx.is_monotonic_increasing or len(idx) < 2:
        raise ValueError("calendar must be sorted, unique, and have at least two sessions")
    if not ids.is_unique or not len(ids) or any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("security IDs must be unique, nonempty strings")
    if any(not f.index.equals(idx) or not f.columns.equals(ids) for f in frames[1:]):
        raise ValueError("all frames must share identical calendar and IDs")
    reject_invalid_price_types(opens, "open")
    reject_invalid_price_types(closes, "close")
    try:
        op = opens.astype(float)
        cl = closes.astype(float)
        sc = scores.astype(float)
    except (TypeError, ValueError) as exc:
        raise ValueError("prices and scores must be numeric") from exc
    for name, frame in (("open", op), ("close", cl)):
        a = frame.to_numpy()
        if np.isinf(a).any() or (a[~np.isnan(a)] <= 0).any():
            raise ValueError(f"{name} prices must be positive finite numbers or NaN")
    if np.isinf(sc.to_numpy()).any():
        raise ValueError("scores must be finite or NaN")
    if eligible.isna().to_numpy().any() or not all(isinstance(v, (bool, np.bool_)) for v in eligible.to_numpy().flat):
        raise ValueError("eligible must contain explicit booleans without missing values")

    # Session labels are not execution times. Event-driven replay must supply
    # actual, timezone-aware opening instants, one for every session.
    if corporate_actions:
        if (idx.tz is None or not isinstance(session_open_at, pd.Series)
                or not session_open_at.index.equals(idx)
                or not isinstance(session_close_at, pd.Series)
                or not session_close_at.index.equals(idx)):
            raise ValueError("corporate actions require timezone-aware sessions and aligned session open and close")
        try:
            opening = pd.DatetimeIndex(session_open_at)
            closing = pd.DatetimeIndex(session_close_at)
        except (TypeError, ValueError) as exc:
            raise ValueError("session open and close must contain timezone-aware timestamps") from exc
        if opening.tz is None or opening.hasnans or not opening.is_unique or not opening.is_monotonic_increasing:
            raise ValueError("session_open_at must contain sorted unique timezone-aware timestamps")
        if closing.tz is None or closing.hasnans or not closing.is_unique or not closing.is_monotonic_increasing:
            raise ValueError("session_close_at must contain sorted unique timezone-aware timestamps")
        local_open = opening.tz_convert("America/New_York")
        local_close = closing.tz_convert("America/New_York")
        # An index item can be either the actual close instant or a session
        # date label (including midnight UTC). For the latter preserve the
        # label's calendar date rather than interpreting midnight as a trade.
        if any(op.date() != cl.date() or
               (label != close and label.date() != cl.date())
               for label, close, op, cl in zip(idx, closing, local_open, local_close)):
            raise ValueError("session open and close must fall on the associated session date")
        ny_open = opening.tz_convert("America/New_York")
        if any((stamp.hour, stamp.minute, stamp.second, stamp.microsecond, stamp.nanosecond) != (9, 30, 0, 0, 0)
               for stamp in ny_open):
            raise ValueError("session_open_at must be the 09:30 US/Eastern regular market open")
        ny_close = closing.tz_convert("America/New_York")
        if any((stamp.hour, stamp.minute, stamp.second, stamp.microsecond, stamp.nanosecond)
               not in ((13, 0, 0, 0, 0), (16, 0, 0, 0, 0)) for stamp in ny_close):
            raise ValueError("session_close_at must be 13:00 or 16:00 US/Eastern")
        if any(cl <= op for op, cl in zip(opening, closing)):
            raise ValueError("session_close_at must be after the session open")
        session_opens = pd.Series(opening, index=idx)
        session_closes = pd.Series(closing, index=idx)
    else:
        session_opens = None
        session_closes = None
        if session_close_at is not None:
            if (idx.tz is None or not isinstance(session_close_at, pd.Series)
                    or not session_close_at.index.equals(idx)):
                raise ValueError("session close must be aligned with timezone-aware sessions")
            try:
                closing = pd.DatetimeIndex(session_close_at)
            except (TypeError, ValueError) as exc:
                raise ValueError("invalid session close") from exc
            if (closing.tz is None or closing.hasnans or not closing.is_unique
                    or not closing.is_monotonic_increasing):
                raise ValueError("session close must be sorted, unique, and timezone-aware")
            ny_closing = closing.tz_convert("America/New_York")
            if any(((cl.hour, cl.minute, cl.second, cl.microsecond, cl.nanosecond)
                    not in ((13, 0, 0, 0, 0), (16, 0, 0, 0, 0))
                    or (label != raw_close and label.date() != cl.date()))
                   for label, raw_close, cl in zip(idx, closing, ny_closing)):
                raise ValueError("session close must be corresponding NYSE 13:00 or 16:00 sessions")
            session_closes = pd.Series(closing, index=idx)

    # Events are applied before that session's opening orders. Dividends use
    # prior-close shares; their entitlement is retained after a later sale.
    # A pending day order for a split or delisted security is cancelled instead
    # of assuming a broker adjusts it. Cash proceeds are receivables until pay.
    event_map: dict[pd.Timestamp, list[CorporateAction]] = {}
    event_keys: set[tuple[pd.Timestamp, str]] = set()
    terminal_dates: dict[str, pd.Timestamp] = {}
    if not isinstance(corporate_actions, list):
        raise ValueError("corporate_actions must be a list")
    for event in corporate_actions:
        if not isinstance(event, CorporateAction) or event.id not in ids:
            raise ValueError("each corporate action must refer to a known permanent ID")
        if event.kind not in {"split", "cash_dividend", "cash_delisting", "mixed_merger", "stock_merger", "stock_spinoff"}:
            raise ValueError("unsupported corporate action")
        if event.currency != "USD" or isinstance(event.value, (bool, np.bool_)):
            raise ValueError("corporate actions must have finite USD values")
        try:
            value = float(event.value)
            effective = pd.Timestamp(event.effective_date)
            known = pd.Timestamp(event.known_at)
            pay = None if event.pay_date is None else pd.Timestamp(event.pay_date)
            available = None if event.pay_available_at is None else pd.Timestamp(event.pay_available_at)
            stock_available = None if event.stock_available_at is None else pd.Timestamp(event.stock_available_at)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("invalid corporate action value or date") from exc
        if not np.isfinite(value) or value < 0 or (event.kind == "split" and value == 0):
            raise ValueError("invalid corporate action value")
        for when in (effective, known, pay, available, stock_available):
            if when is not None and (pd.isna(when) or (when.tz is None) != (idx.tz is None)):
                raise ValueError("action dates must be valid and match calendar timezone awareness")
        if effective not in idx or known > session_opens.loc[effective]:
            raise ValueError("action effective session or availability is invalid")
        if event.kind in {"mixed_merger", "stock_merger", "stock_spinoff"}:
            if (not isinstance(event.successor_id, str) or event.successor_id not in ids
                    or event.successor_id == event.id or isinstance(event.stock_ratio, (bool, np.bool_, complex, np.complexfloating))):
                raise ValueError("stock action requires a different known successor security ID")
            try:
                stock_ratio = float(event.stock_ratio)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("stock action needs an explicit positive stock ratio") from exc
            if (not np.isfinite(stock_ratio) or stock_ratio <= 0
                    or stock_available is None or stock_available < session_opens.loc[effective]):
                raise ValueError("stock action needs a positive ratio and actual stock availability")
            if event.kind == "mixed_merger" and (value <= 0 or event.entitlement_policy is not None):
                raise ValueError("mixed merger needs positive cash consideration and no spin-off entitlement policy")
            if event.kind == "stock_merger" and (value != 0 or event.entitlement_policy is not None):
                raise ValueError("stock merger needs zero cash and no spin-off entitlement policy")
            if event.kind == "stock_spinoff" and (value != 0 or event.entitlement_policy != "previous_close_no_due_bill"):
                raise ValueError("stock spin-off requires zero cash and verified previous-close entitlement without due bill")
        elif any(x is not None for x in (event.successor_id, event.stock_ratio, event.stock_available_at)):
            raise ValueError("stock merger fields are invalid on other action types")
        if event.kind not in {"mixed_merger", "stock_merger", "stock_spinoff"} and event.entitlement_policy is not None:
            raise ValueError("entitlement policy is valid only for stock spin-off")
        if event.kind in {"split", "stock_merger", "stock_spinoff"} and (pay is not None or available is not None):
            raise ValueError("split and stock-only actions must not specify a cash payment")
        if event.kind not in {"split", "stock_merger", "stock_spinoff"}:
            if pay is None or available is None:
                raise ValueError("cash action needs payment date and timezone-aware actual availability")
            # pay_date is a date label, not the event's or session's close
            # timestamp. Compare local session dates, then use the separate
            # pay_available_at instant to decide when funds can be spent.
            local_pay = pay.tz_convert("America/New_York")
            if (local_pay != local_pay.normalize()
                    or local_pay.date() < session_opens.loc[effective].tz_convert("America/New_York").date()
                    or available.tz_convert("America/New_York").date() < local_pay.date()):
                raise ValueError("invalid US/Eastern payment date label or actual availability")
        key = (effective, event.id)
        if key in event_keys:
            raise ValueError("multiple actions for one security in one session are unsupported")
        event_keys.add(key)
        event_map.setdefault(effective, []).append(event)
        if event.kind in {"cash_delisting", "mixed_merger", "stock_merger"}:
            if event.id in terminal_dates:
                raise ValueError("duplicate cash delisting")
            terminal_dates[event.id] = effective
    for date, actions in event_map.items():
        for event in actions:
            if event.id in terminal_dates and date > terminal_dates[event.id]:
                raise ValueError("corporate action after cash delisting is unsupported")
    # The effect of another action on not-yet-delivered successor shares is
    # not modelled; never silently invent adjustments or additional rights.
    for effective, actions in event_map.items():
        for event in actions:
            if event.kind not in {"mixed_merger", "stock_merger", "stock_spinoff"}:
                continue
            if event.successor_id in terminal_dates and terminal_dates[event.successor_id] <= effective:
                raise ValueError("mixed merger successor is already terminated")
            delivery_sessions = idx[session_closes >= pd.Timestamp(event.stock_available_at)]
            first_delivery_session = delivery_sessions[0] if len(delivery_sessions) else idx[-1]
            for day, other_actions in event_map.items():
                if (effective <= day <= first_delivery_session
                        and any(other.id == event.successor_id for other in other_actions)):
                    raise ValueError("successor action before stock delivery is unsupported")
    for name, date in terminal_dates.items():
        if eligible.loc[idx >= date, name].any():
            raise ValueError("delisted security cannot remain eligible")

    # A US session can close on the following calendar day in the input
    # timezone. Its exchange date, including month-end, is New York local.
    if session_closes is not None:
        session_dates = pd.DatetimeIndex(session_closes).tz_convert("America/New_York")
    elif idx.tz is not None and any(stamp != stamp.normalize() for stamp in idx):
        session_dates = idx.tz_convert("America/New_York")
    else:
        # Existing standalone replay accepts midnight session-date labels.
        session_dates = idx
    signals: set[pd.Timestamp] = set()
    for raw in signal_dates:
        date = pd.Timestamp(raw)
        if date not in idx or date in signals:
            raise ValueError("signal dates must be unique sessions")
        i = idx.get_loc(date)
        if (i + 1 >= len(idx) or
                (session_dates[i + 1].year, session_dates[i + 1].month) ==
                (session_dates[i].year, session_dates[i].month)):
            raise ValueError("signal must be a month-end session followed by next-month session")
        signals.add(date)

    cash = INITIAL_CASH
    held = pd.Series(0.0, index=ids)
    pending: dict[str, float] | None = None
    selections: dict[pd.Timestamp, tuple[str, ...] | None] = {}
    daily_rows: list[dict] = []
    position_rows: list[pd.Series] = []
    stock_receivable_rows: list[pd.Series] = []
    orders: list[dict] = []
    event_rows: list[dict] = []
    claims: list[tuple[pd.Timestamp, pd.Timestamp, str, float, str, pd.Timestamp]] = []
    stock_claims: list[tuple[pd.Timestamp, str, str, float, float, pd.Timestamp]] = []
    for date in idx:
        fees = 0.0
        traded_notional = 0.0
        def cancel_pending(name: str, before: float) -> None:
            if pending is None:
                return
            requested = pending.pop(name, 0.0) - before
            if requested != 0:
                orders.append({"date": date, "id": name, "requested_shares": requested,
                               "filled_shares": 0.0, "price": None, "fee": 0.0,
                               "status": "cancelled_event"})
            pending[name] = float(held[name])
        for event in sorted(event_map.get(date, []), key=lambda item: item.id):
            before = float(held[event.id])
            value = float(event.value)
            receivable_delta = 0.0
            stock_delta = 0.0
            if event.kind == "split":
                held[event.id] *= value
                if not np.isfinite(held[event.id]):
                    raise ArithmeticError("split produces invalid share quantity")
            else:
                receivable_delta = before * value
                if not np.isfinite(receivable_delta):
                    raise ArithmeticError("cash action produces invalid receivable")
                if receivable_delta:
                    claims.append((pd.Timestamp(event.pay_available_at), pd.Timestamp(event.pay_date),
                                   event.id, receivable_delta, event.kind, pd.Timestamp(event.known_at)))
                if event.kind in {"mixed_merger", "stock_merger", "stock_spinoff"}:
                    stock_delta = before * float(event.stock_ratio)
                    if not np.isfinite(stock_delta):
                        raise ArithmeticError("mixed merger produces invalid stock claim")
                    if stock_delta:
                        stock_claims.append((pd.Timestamp(event.stock_available_at), event.id,
                                             event.successor_id, stock_delta,
                                             float(event.stock_ratio), pd.Timestamp(event.known_at)))
                if event.kind in {"cash_delisting", "mixed_merger", "stock_merger"}:
                    held[event.id] = 0.0
            event_rows.append({"date": date, "id": event.id, "kind": event.kind,
                               "shares_before": before, "shares_after": float(held[event.id]),
                               "cash_delta": 0.0, "receivable_delta": receivable_delta,
                               "pay_date": event.pay_date, "pay_available_at": event.pay_available_at,
                               "known_at": event.known_at, "value": value,
                               "successor_id": event.successor_id, "stock_ratio": event.stock_ratio,
                               "stock_available_at": event.stock_available_at,
                               "entitlement_policy": event.entitlement_policy,
                               "stock_receivable_delta": stock_delta})
            if event.kind in {"split", "cash_delisting", "mixed_merger", "stock_merger"}:
                cancel_pending(event.id, before)
            if event.kind in {"mixed_merger", "stock_merger", "stock_spinoff"} and stock_delta > 0:
                cancel_pending(event.successor_id, float(held[event.successor_id]))
        def settle_claims(as_of: pd.Timestamp, phase: str) -> None:
            nonlocal cash, claims, stock_claims
            remaining_claims: list[tuple[pd.Timestamp, pd.Timestamp, str, float, str, pd.Timestamp]] = []
            for available, pay, name, amount, claim_kind, known in claims:
                if available <= as_of:
                    cash += amount
                    event_rows.append({"date": date, "id": name, "kind": "cash_payment",
                                       "shares_before": float(held[name]), "shares_after": float(held[name]),
                                       "cash_delta": amount, "receivable_delta": -amount,
                                       "pay_date": pay, "pay_available_at": available,
                                       "known_at": known, "value": None, "claim_kind": claim_kind,
                                       "payment_phase": phase})
                else:
                    remaining_claims.append((available, pay, name, amount, claim_kind, known))
            claims = remaining_claims
            remaining_stock = []
            for available, original, target, quantity, ratio, known in stock_claims:
                if available <= as_of:
                    before = float(held[target])
                    # A pre-open delivery can change an outstanding requested
                    # order; cancel, rather than revise, that order at the open.
                    if phase == "pre_open":
                        cancel_pending(target, before)
                    held[target] += quantity
                    if not np.isfinite(held[target]):
                        raise ArithmeticError("stock delivery produces invalid share quantity")
                    if phase == "pre_open" and pending is not None:
                        pending[target] = float(held[target])
                    event_rows.append({"date": date, "id": target, "kind": "stock_delivery",
                                       "shares_before": before, "shares_after": float(held[target]),
                                       "cash_delta": 0.0, "receivable_delta": 0.0,
                                       "known_at": known, "payment_phase": phase,
                                       "stock_available_at": available, "source_id": original,
                                       "successor_id": target, "stock_ratio": ratio,
                                       "stock_receivable_delta": -quantity})
                else:
                    remaining_stock.append((available, original, target, quantity, ratio, known))
            stock_claims = remaining_stock

        if session_opens is not None:
            settle_claims(session_opens.loc[date], "pre_open")
        if pending is not None:
            open_row = op.loc[date]
            relevant = set(pending) | set(held[held > 0].index)
            changes = {name: pending.get(name, 0.0) - held[name] for name in relevant}
            sell_names = sorted(name for name in changes if changes[name] < 0)
            buy_names = sorted(name for name in changes if changes[name] > 0)

            def execute(name: str, buy_fraction: float = 1.0) -> None:
                nonlocal cash, fees, traded_notional
                requested = changes[name]
                price = open_row[name]
                filled = 0.0
                if pd.notna(price):
                    if requested < 0:
                        filled = requested
                    else:
                        filled = requested * buy_fraction
                    notional = abs(filled) * price
                    fee = notional * _fee_rate
                    cash -= filled * price + fee
                    held[name] += filled
                    fees += fee
                    traded_notional += notional
                status = "unfilled" if filled == 0 else ("filled" if filled == requested else "partial")
                orders.append({"date": date, "id": name, "requested_shares": requested,
                               "filled_shares": filled, "price": float(price) if pd.notna(price) else None,
                               "fee": abs(filled) * price * _fee_rate if pd.notna(price) else 0.0,
                               "status": status})
            for name in sell_names:
                execute(name)
            buy_cost = sum(
                changes[name] * open_row[name] * (1 + _fee_rate)
                for name in buy_names if pd.notna(open_row[name])
            )
            buy_fraction = min(1.0, max(0.0, cash) / buy_cost) if buy_cost else 0.0
            for name in buy_names:
                execute(name, buy_fraction)
            if -1e-7 < cash < 0:
                cash = 0.0  # sub-microcent floating-point roundoff only
            if cash < 0:
                raise ArithmeticError("cash account cannot borrow")
            pending = None
        if session_closes is not None:
            settle_claims(session_closes.loc[date], "pre_close")
        # A small share quantity can still have material value at a high
        # post-split price. No positive holding may be dropped from NAV or
        # from the held-position close-price requirement.
        live = held[held > 0]
        if any(pd.isna(cl.at[date, name]) for name in live.index):
            raise ValueError(f"missing close for held position at {date}")
        receivables = sum(amount for _, _, _, amount, _, _ in claims)
        pending_stock = pd.Series(0.0, index=ids)
        for _, _, target, quantity, _, _ in stock_claims:
            pending_stock[target] += quantity
        outstanding = pending_stock[pending_stock > 0]
        if any(pd.isna(cl.at[date, name]) for name in outstanding.index):
            raise ValueError(f"missing close for undelivered stock claim at {date}")
        stock_receivable_value = float((outstanding * cl.loc[date, outstanding.index]).sum())
        nav = cash + receivables + stock_receivable_value + float((live * cl.loc[date, live.index]).sum())
        if not np.isfinite(cash) or not np.isfinite(receivables) or not np.isfinite(nav):
            raise ArithmeticError("account contains non-finite values")
        daily_rows.append({"date": date, "cash": cash, "nav": nav,
                           "receivables": receivables,
                           "stock_receivable_value": stock_receivable_value,
                           "fees": fees, "traded_notional": traded_notional})
        position_rows.append(held.copy())
        stock_receivable_rows.append(pending_stock)
        if date in signals:
            candidates = [name for name in ids if eligible.at[date, name] and pd.notna(sc.at[date, name])]
            if any(pd.isna(cl.at[date, name]) for name in candidates):
                raise ValueError(f"eligible signal has missing current close at {date}")
            candidates.sort(key=lambda name: (-sc.at[date, name], name))
            if len(candidates) < 2 or sc.loc[date, candidates].nunique() < 2:
                selections[date] = None
            else:
                count = len(candidates) if benchmark else max(1, floor(len(candidates) * 0.1))
                chosen = tuple(candidates[:count])
                selections[date] = chosen
                target_value = nav / len(chosen)
                pending = {name: max(0.0, target_value / cl.at[date, name] - pending_stock[name])
                           for name in chosen}

    return Replay(
        daily=pd.DataFrame(daily_rows).set_index("date"),
        positions=pd.DataFrame(position_rows, index=idx),
        orders=pd.DataFrame(orders, columns=["date", "id", "requested_shares", "filled_shares", "price", "fee", "status"]),
        selections=selections,
        events=pd.DataFrame(event_rows, columns=["date", "id", "kind", "shares_before", "shares_after", "cash_delta", "receivable_delta", "pay_date", "pay_available_at", "known_at", "value", "claim_kind", "payment_phase", "successor_id", "stock_ratio", "stock_available_at", "stock_receivable_delta", "source_id", "entitlement_policy"]),
        stock_receivables=pd.DataFrame(stock_receivable_rows, index=idx),
    )


def replay_cash_account(
    opens: pd.DataFrame, closes: pd.DataFrame, scores: pd.DataFrame,
    eligible: pd.DataFrame, signal_dates: list[pd.Timestamp], *,
    confirmed_no_corporate_actions_or_delistings: bool = False, benchmark: bool = False,
    corporate_actions: list[CorporateAction] | None = None,
    confirmed_complete_corporate_actions: bool = False,
    session_open_at: pd.Series | None = None, session_close_at: pd.Series | None = None,
) -> Replay:
    """Frozen cash account charging exactly 10bp per executed notional."""
    return _replay_cash_account(
        opens, closes, scores, eligible, signal_dates,
        confirmed_no_corporate_actions_or_delistings=confirmed_no_corporate_actions_or_delistings,
        benchmark=benchmark, corporate_actions=corporate_actions,
        confirmed_complete_corporate_actions=confirmed_complete_corporate_actions,
        session_open_at=session_open_at, session_close_at=session_close_at, _fee_rate=0.001,
    )


def replay_zero_fee_counterfactual(
    opens: pd.DataFrame, closes: pd.DataFrame, scores: pd.DataFrame,
    eligible: pd.DataFrame, signal_dates: list[pd.Timestamp], *,
    confirmed_no_corporate_actions_or_delistings: bool = False, benchmark: bool = False,
    corporate_actions: list[CorporateAction] | None = None,
    confirmed_complete_corporate_actions: bool = False,
    session_open_at: pd.Series | None = None, session_close_at: pd.Series | None = None,
) -> ZeroFeeReplay:
    """Separately replay the fixed zero-fee hypothetical, never the net gate."""
    result = _replay_cash_account(
        opens, closes, scores, eligible, signal_dates,
        confirmed_no_corporate_actions_or_delistings=confirmed_no_corporate_actions_or_delistings,
        benchmark=benchmark, corporate_actions=corporate_actions,
        confirmed_complete_corporate_actions=confirmed_complete_corporate_actions,
        session_open_at=session_open_at, session_close_at=session_close_at, _fee_rate=0.0,
    )
    return ZeroFeeReplay(result.daily, result.positions, result.orders, result.selections,
                         result.events, result.stock_receivables)
