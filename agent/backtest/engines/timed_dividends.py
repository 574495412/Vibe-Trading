"""Explicit HK dividend valuation clocks, used by the native cash account.

Local research contract, not a broker custody/FX model. Daily observations and
notices become usable strictly AFTER their known_date. The same lagged FX mark
is used at the session open and close; final issuer conversion then fixes HKD.
This module values one entitlement; BaseEngine retains all account ownership.
"""
from __future__ import annotations

from bisect import bisect_left
from copy import deepcopy
from datetime import date
import math


def _day(value, field):
    if not isinstance(value, str):
        raise ValueError(f"timed dividend {field} requires an ISO date")
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"timed dividend {field} requires an ISO date") from exc
    return value


def _number(value, field, minimum=0.0, maximum=math.inf, strict=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < minimum or value > maximum
            or (strict and value == minimum)):
        raise ValueError(f"invalid timed dividend {field}")
    return float(value)


def _source(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"timed dividend requires {field} evidence")


class TimedDividends:
    """Validate frozen event/FX contracts and return causal per-share marks."""

    def __init__(self, events, fx_observations, max_age_days=10):
        if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 1:
            raise ValueError("timed dividend FX maximum age requires a positive integer")
        self.max_age_days = max_age_days
        if not isinstance(fx_observations, list) or not all(isinstance(q, dict) for q in fx_observations):
            raise ValueError("timed dividend FX observations require a list of records")
        self.events = {}
        keys = set()
        for original in events:
            if original["kind"] != "dividend":
                continue
            event = deepcopy(original)
            for field in ("dividend_id", "symbol", "source", "tax_source"):
                _source(event.get(field), field)
            if "amount" in event:
                raise ValueError("timed dividend cannot use ambiguous legacy amount")
            ex = _day(event.get("date"), "date")
            announcement = _day(event.get("announcement_date"), "announcement_date")
            if announcement >= ex:
                raise ValueError("timed dividend announcement must be known before ex-date open")
            currency = event.get("declared_currency")
            if not isinstance(currency, str) or currency not in {"HKD", "USD", "CNY"}:
                raise ValueError("unsupported timed dividend currency")
            _number(event.get("declared_amount"), "declared_amount", strict=True)
            _number(event.get("withholding_rate"), "withholding_rate", maximum=1)
            if "pay_date" not in event:
                raise ValueError("timed dividend requires explicit pay_date or null")
            pay = event["pay_date"]
            if pay is None:
                if event.get("pay_notice_date") is not None:
                    raise ValueError("unknown timed dividend payment cannot have a payment notice")
            else:
                _day(pay, "pay_date")
                notice = _day(event.get("pay_notice_date"), "pay_notice_date")
                _source(event.get("pay_source"), "pay_source")
                if notice > pay or pay < ex:
                    raise ValueError("invalid timed dividend payment clock")
            conversion_fields = {"final_hkd_amount", "conversion_date", "conversion_known_date", "conversion_source"}
            supplied = conversion_fields.intersection(event)
            if supplied:
                if supplied != conversion_fields or currency == "HKD":
                    raise ValueError("timed foreign dividend requires a complete conversion bundle")
                _number(event["final_hkd_amount"], "final_hkd_amount", strict=True)
                # A final published amount can be evidenced without the issuer
                # disclosing the day on which it fixed FX. Never invent it.
                conversion = (_day(event["conversion_date"], "conversion_date")
                              if event["conversion_date"] is not None else None)
                known = _day(event["conversion_known_date"], "conversion_known_date")
                _source(event["conversion_source"], "conversion_source")
                # Declaration evidence may be a later reaffirming notice. Only
                # each independent knowledge clock, not their relative order,
                # controls what is usable at the entitlement session.
                if conversion is not None and (conversion > known or (pay and conversion > pay)):
                    raise ValueError("invalid timed dividend conversion clock")
            identity = event["dividend_id"]
            key = (event["symbol"], ex)
            if identity in self.events or key in keys:
                raise ValueError("duplicate timed dividend entitlement")
            keys.add(key)
            self.events[identity] = event
        self._quotes = {}
        quote_keys = set()
        for original in fx_observations:
            quote = deepcopy(original)
            currency = quote.get("currency")
            if not isinstance(currency, str) or currency not in {"USD", "CNY"}:
                raise ValueError("unsupported timed dividend FX currency")
            observed = _day(quote.get("date"), "FX date")
            known = _day(quote.get("known_date"), "FX known_date")
            _source(quote.get("source"), "FX source")
            _number(quote.get("hkd_per_unit"), "hkd_per_unit", strict=True)
            if known < observed or (currency, observed) in quote_keys:
                raise ValueError("invalid or duplicate timed dividend FX observation")
            quote_keys.add((currency, observed))
            self._quotes.setdefault(currency, []).append(quote)
        self._known_dates = {}
        for currency, quotes in self._quotes.items():
            quotes.sort(key=lambda q: q["date"])
            known_dates = [q["known_date"] for q in quotes]
            if known_dates != sorted(known_dates):
                raise ValueError("timed dividend FX availability must follow observation order")
            self._known_dates[currency] = known_dates

    def fx(self, currency, day):
        quotes = self._quotes.get(currency, [])
        i = bisect_left(self._known_dates.get(currency, []), day) - 1
        if i < 0:
            raise ValueError(f"MISSING_OBSERVED_DIVIDEND_FX:{currency}:{day}")
        quote = quotes[i]
        if (date.fromisoformat(day) - date.fromisoformat(quote["date"])).days > self.max_age_days:
            raise ValueError(f"STALE_OBSERVED_DIVIDEND_FX:{currency}:{day}")
        return quote

    def mark(self, dividend_id, day, unknown_claim_value="gross"):
        """A net per-share receivable mark, never an account or return series."""
        _day(day, "mark day")
        if unknown_claim_value not in {"gross", "zero"}:
            raise ValueError("timed dividend unknown claim value must be gross or zero")
        event = self.events[dividend_id]
        if day < event["date"]:
            raise ValueError("timed dividend cannot mark an unearned entitlement")
        pay_known = bool(event["pay_date"] and event["pay_notice_date"] < day)
        fixed = event["declared_currency"] == "HKD"
        conversion_known = bool(event.get("conversion_known_date", "9999") < day)
        # A known payment without any evidenced currency conversion cannot turn
        # the last estimated spot value into spendable HKD.
        if (pay_known and day > event["pay_date"] and not fixed
                and "final_hkd_amount" not in event):
            raise ValueError(f"MISSING_DIVIDEND_FINAL_CONVERSION:{dividend_id}:{day}")
        mark = {"dividend_id": dividend_id, "date": day,
                "pay_known": pay_known, "released": False, "receivable_date": None}
        if not pay_known and unknown_claim_value == "zero":
            return {**mark, "phase": "unknown_payment_zero", "net_hkd_per_share": 0.0}
        if fixed:
            gross = event["declared_amount"]
            mark.update(phase="declared_hkd", valuation_source=event["source"])
        elif conversion_known:
            gross = event["final_hkd_amount"]
            mark.update(phase="final_conversion", valuation_source=event["conversion_source"],
                        conversion_known_date=event["conversion_known_date"],
                        conversion_date=event["conversion_date"],
                        conversion_date_status="not_disclosed" if event["conversion_date"] is None else "reported")
        else:
            quote = self.fx(event["declared_currency"], day)
            gross = event["declared_amount"] * quote["hkd_per_unit"]
            mark.update(phase="observed_fx_estimate", fx_date=quote["date"], fx_known_date=quote["known_date"],
                        hkd_per_unit=quote["hkd_per_unit"], valuation_source=quote["source"])
        mark["net_hkd_per_share"] = gross * (1 - event["withholding_rate"])
        if not math.isfinite(gross) or not math.isfinite(mark["net_hkd_per_share"]):
            raise ValueError(f"NONFINITE_DIVIDEND_FX_MARK:{dividend_id}:{day}")
        if pay_known and (fixed or conversion_known):
            mark["receivable_date"] = event["pay_date"]
            mark["released"] = day > event["pay_date"]
        return mark
