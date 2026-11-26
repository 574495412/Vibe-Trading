"""Opt-in sourced 1:1 common-stock successor, with modeled delivery only.

This validates a declared completion clock before an existing native stock
transfer. It creates no cash, fractional share, fee, or broker confirmation.
"""
from datetime import date, datetime, time, timedelta
import math
import re
from zoneinfo import ZoneInfo


def _stamp(value):
    try:
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("Successor completion requires timezone-aware publication and availability") from error
    if value.tzinfo is None:
        raise ValueError("Successor completion requires timezone-aware publication and availability")
    return value


def validate_stock_successor(event, *, us_cash_account, whole_shares):
    if not us_cash_account or not whole_shares or event.get("us_sourced_stock_successor_contract") is not True:
        raise ValueError("Sourced successor requires a native US whole-share cash account")
    if (event.get("kind") != "merger" or not isinstance(event.get("symbol"), str) or not event["symbol"].endswith(".US")
            or not isinstance(event.get("child"), str) or not event["child"].endswith(".US") or event["child"] == event["symbol"]):
        raise ValueError("Sourced successor requires distinct US parent and successor symbols")
    if (type(event.get("ratio")) not in {int, float} or event["ratio"] != 1
            or type(event.get("amount")) not in {int, float} or event["amount"] != 0):
        raise ValueError("Sourced successor supports only exact 1:1 stock and no cash")
    if any(event.get(k) for k in ("us_known_cash_merger_contract", "us_known_mixed_merger_cash_contract",
            "us_stock_merger_cil_contract", "us_contingent_merger_contract", "contingent_right", "pay_date")):
        raise ValueError("Sourced successor cannot mix cash, fractional or contingent contracts")
    for key in ("old_issuer_cik", "new_issuer_cik"):
        if not isinstance(event.get(key), str) or not re.fullmatch(r"[0-9]{10}", event[key]) or int(event[key]) <= 0:
            raise ValueError("Sourced successor needs explicit old and new issuer CIKs")
    for key in ("old_share_class", "new_share_class", "source", "completion_source", "stock_entitlement_source",
            "stock_entitlement_id", "availability_source", "availability_model"):
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise ValueError("Sourced successor needs class, completion, identity and stock-entitlement evidence")
    if (event.get("old_security_type") != "common_stock" or event.get("new_security_type") != "common_stock"
            or event.get("quote_currency") != "USD" or event.get("completion_confirmed") is not True
            or event.get("broker_delivery_certified") is not False
            or event.get("stock_delivery_model") != "effective_session_then_native_liquidation"):
        raise ValueError("Sourced successor requires common stock, USD and explicitly modeled delivery")
    for key in ("date", "legal_date", "last_trade_date"):
        value = event.get(key)
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Sourced successor requires ISO legal, last-trade and processing dates")
    if not event["last_trade_date"] < event["date"] or not event["last_trade_date"] <= event["legal_date"] <= event["date"]:
        raise ValueError("Sourced successor legal/trading/processing dates conflict")
    available, published = _stamp(event.get("completion_available_at")), _stamp(event.get("completion_published_at"))
    if available != published + timedelta(hours=1):
        raise ValueError("Sourced successor availability requires the one-hour publication buffer")
    local = available.astimezone(ZoneInfo("America/New_York"))
    phase = event.get("successor_processing_phase", "open")
    if phase not in {"open", "close"}:
        raise ValueError("Successor processing phase must be open or close")
    boundary = datetime.combine(date.fromisoformat(event["date"]),time(9,30),ZoneInfo("America/New_York"))
    if phase == "close":
        import exchange_calendars as xcals
        import pandas as pd
        calendar = xcals.get_calendar("XNYS", start="2000-01-01", end="2035-12-31")
        day = pd.Timestamp(event["date"])
        if not calendar.is_session(day) or event["date"] != event["legal_date"]:
            raise ValueError("Close successor must use its actual legal XNYS session")
        boundary = calendar.session_close(day).to_pydatetime()
        basis_source = event.get("stock_consideration_basis_source")
        if (event.get("stock_consideration_basis") not in {"mandatory_1to1", "non_election_default_1to1"}
                or not isinstance(basis_source, str) or not basis_source.strip()):
            raise ValueError("Close successor requires explicit mandatory or non-election stock basis")
    if local > boundary or local.date() < date.fromisoformat(event["legal_date"]):
        raise ValueError("Successor completion is not available by the processing " + phase)


def stock_successor_entitlement(event, quantity, session, quote):
    if session != event["date"]:
        raise ValueError("Sourced successor requires the exact processing session")
    if isinstance(quantity, bool) or not math.isfinite(quantity) or quantity <= 0 or quantity != int(quantity):
        raise ValueError("Sourced successor requires positive whole parent shares")
    values = [quote.get(name) for name in ("open", "high", "low", "close")]
    if any(type(v) not in {float,int} or not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("Sourced successor requires a valid observed child quote")
    op, hi, lo, cl = values
    if hi < max(op,lo,cl) or lo > min(op,hi,cl):
        raise ValueError("Sourced successor requires a valid observed child quote")
    result = dict(stock_entitlement_id=event["stock_entitlement_id"],symbol=event["symbol"],child=event["child"],
        parent_quantity=int(quantity),whole_child_quantity=int(quantity),legal_date=event["legal_date"],processing_date=session,
        old_issuer_cik=event["old_issuer_cik"],new_issuer_cik=event["new_issuer_cik"],
        old_share_class=event["old_share_class"],new_share_class=event["new_share_class"],
        stock_entitlement_source=event["stock_entitlement_source"],completion_source=event["completion_source"],
        completion_available_at=event["completion_available_at"],availability_source=event["availability_source"],
        availability_model=event["availability_model"],stock_delivery_model=event["stock_delivery_model"],
        cash_created=0.,fractional_shares_created=0.,broker_delivery_certified=False,historical_source_vintage_certified=False)
    if event.get("successor_processing_phase") == "close":
        result.update(successor_processing_phase="close", stock_consideration_basis=event["stock_consideration_basis"],
                      stock_consideration_basis_source=event["stock_consideration_basis_source"])
    return result
