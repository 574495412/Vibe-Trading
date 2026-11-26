"""Explicit US cash-plus-nontransferable-right merger entitlement scenarios.

No synthetic fill, broker payment, tradable successor or rights settlement is
inferred. Known cash and scenario-marked rights stay locked indefinitely when
the payment/realization clock is unknown. This is a local native extension.
"""
from __future__ import annotations

from datetime import date
import math


def validate_contingent_merger(event: dict, *, us_cash_account: bool) -> None:
    if (not us_cash_account or event.get("kind") != "merger"
            or event.get("child") or event.get("pay_date")
            or event.get("right_transferable") is not False):
        raise ValueError("contingent merger requires US cash, no child, unknown payment and nontransferable right")
    for key in ("date", "notice_date", "last_trade_date"):
        value = event.get(key)
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("contingent merger requires ISO announcement/trading clocks")
    if not event["notice_date"] <= event["last_trade_date"] < event["date"]:
        raise ValueError("contingent merger requires a prior observed trading-stop notice")
    for key in ("source", "rights_source", "rights_id", "valuation_scenario_source"):
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise ValueError("contingent merger requires source, rights identity and explicit scenario evidence")
    for key in ("amount", "right_units_per_share", "right_max_cash", "right_scenario_mark"):
        value = event.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError("invalid contingent merger amount or right valuation")
    if event["amount"] <= 0 or event["right_units_per_share"] <= 0 or event["right_max_cash"] <= 0:
        raise ValueError("contingent merger requires positive contractual cash and right units")
    if event["right_scenario_mark"] > event["right_max_cash"]:
        raise ValueError("contingent right scenario exceeds contractual ceiling")


def entitlement(event: dict, quantity: float, session: str) -> dict:
    """Separate contractual cash from unobserved contingent value and liquidity."""
    units = quantity * event["right_units_per_share"]
    return {"symbol": event["symbol"], "effective_date": event["date"], "processed_session": session,
            "parent_quantity": quantity, "cash_entitlement": quantity * event["amount"],
            "cash_payment_date": None, "cash_payment_verified": False,
            "rights_id": event["rights_id"], "right_quantity": units,
            "right_scenario_mark": event["right_scenario_mark"],
            "right_scenario_value": units * event["right_scenario_mark"],
            "right_contractual_maximum": units * event["right_max_cash"],
            "right_transferable": False, "right_realization_unknown": True,
            "spendable_cash": 0.0, "source": event["source"], "rights_source": event["rights_source"],
            "valuation_scenario_source": event["valuation_scenario_source"]}
