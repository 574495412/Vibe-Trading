"""Sourced event-day gross security-return components for factor inputs.

This is a local input extension, not a portfolio/account simulator. Values use
legal share ratios and observed same-session closes; they create no custody,
cash, sale, tax result or fractional cash-in-lieu. Unknown cash remains unknown.
"""
from datetime import date
from fractions import Fraction
from pathlib import Path
import hashlib
import math
import re

import pandas as pd


def _day(value):
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
        raise ValueError("Return input dates require exact ISO days")
    return pd.Timestamp(value)


def _clock(value):
    stamp=pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError("Return input knowledge clocks must be timezone aware")
    return stamp


def _source(record):
    path=record.get("source_path")
    digest=record.get("source_sha256")
    if not isinstance(path,str) or not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest):
        raise ValueError("Return inputs require source bytes and SHA256")
    if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=digest:
        raise ValueError("Return input source bytes changed")


def _identity(record):
    if (not isinstance(record.get("security_id"),str) or not record["security_id"].strip()
            or not isinstance(record.get("issuer_cik"),str) or not re.fullmatch(r"[0-9]{10}",record["issuer_cik"])
            or int(record["issuer_cik"])<=0 or not record.get("share_class")
            or record.get("security_type") not in {"common_stock","ordinary_shares"}
            or record.get("quote_currency")!="USD"):
        raise ValueError("Return inputs require explicit security, issuer, class and USD quotes")
    return tuple(record[k] for k in ("security_id","issuer_cik","share_class","security_type","quote_currency"))


def _quote(record,day):
    _source(record)
    _identity(record)
    if record.get("price_basis")!="reviewed_nominal_candidate" or not record.get("unit_review_source"):
        raise ValueError("Provider quote or adjusted close is not a reviewed nominal candidate")
    if _day(record.get("date"))!=day:
        raise ValueError("Event return cannot use a later, earlier or substitute quote")
    expected_close=day.tz_localize("America/New_York")+pd.Timedelta(hours=16)
    known=_clock(record.get("known_at"))
    if known<expected_close:
        raise ValueError("Event return closing price cannot be known before that session closes")
    frame=pd.read_csv(record["source_path"],index_col=0,parse_dates=True,float_precision="round_trip")
    if (not isinstance(frame.index,pd.DatetimeIndex) or not frame.index.is_unique or not frame.index.is_monotonic_increasing or frame.index.tz is not None
            or not frame.index.equals(frame.index.normalize()) or "close" not in frame or day not in frame.index):
        raise ValueError("Event return quote requires one observed, uniquely indexed session")
    value=float(frame.at[day,"close"])
    if not math.isfinite(value) or value<=0:
        raise ValueError("Event return quote must be positive and finite")
    return value,known


def _cash(record):
    if not isinstance(record,dict):raise ValueError("Require explicit reviewed or unknown cash terms")
    if record.get("status")=="unknown":return None,None
    if record.get("status")!="reviewed":raise ValueError("Unknown cash must not become a zero default")
    _source(record)
    amount=record.get("amount_per_previous_share")
    if type(amount) not in {int,float} or not math.isfinite(amount) or amount<0 or record.get("currency")!="USD":
        raise ValueError("Cash input requires reviewed finite nonnegative USD per previous share")
    return float(amount),_clock(record.get("known_at"))


def reviewed_event_return_components(event, *, previous_quote, end_quotes, ordinary_cash,
                                     cash_consideration, sessions, as_of):
    """Resolve one event's wealth numerator and, only if complete, gross return.

    `distribution` retains exactly one old parent share plus explicit children.
    `successor` exchanges it for exactly one ordinary/common successor share.
    Fractions value economic feature rights only: no fractional broker fill is
    asserted. All cash inputs are in previous-share units, avoiding the separate
    current-share split convention of ordinary factor panels.

    A late historical source may be used by a later requested factor as-of, but
    not by an earlier one. The returned availability clock preserves that lag;
    this function does not claim that the return was known at the event close.
    """
    _source(event)
    if not isinstance(event.get("event_id"),str) or not event["event_id"] or event.get("kind") not in {"distribution","successor"}:
        raise ValueError("Require a uniquely identified supported economic event")
    if event.get("legal_terms_reviewed") is not True or not event.get("legal_ratio_source"):
        raise ValueError("Share ratios require reviewed legal terms, not vendor price factors")
    day,prior=_day(event.get("date")),_day(event.get("previous_session"))
    grid=pd.DatetimeIndex(sessions)
    if (grid.empty or grid.tz is not None or not grid.is_unique or not grid.is_monotonic_increasing
            or not grid.equals(grid.normalize()) or day not in grid or grid.get_loc(day)==0
            or grid[grid.get_loc(day)-1]!=prior):
        raise ValueError("Event return requires adjacent actual supplied market sessions")
    as_of=_clock(as_of)
    if as_of<day.tz_localize("America/New_York")+pd.Timedelta(hours=16):
        raise ValueError("Factor observation precedes the event session close")
    clocks=[_clock(event.get("terms_known_at"))]
    previous,known=_quote(previous_quote,prior);clocks.append(known)
    old_id=_identity(previous_quote)
    if event.get("previous_security_id")!=old_id[0]:raise ValueError("Event previous issuer/security mismatch")
    legs=event.get("legs")
    if not isinstance(legs,list) or not legs or len(legs)>4:raise ValueError("Require explicit bounded stock entitlement legs")
    seen=set();rows=[];value=0.;retained=0
    for leg in legs:
        key=leg.get("security_id")
        if key in seen or key not in end_quotes:raise ValueError("Duplicate or missing event stock entitlement quote")
        seen.add(key)
        numerator,denominator=leg.get("quantity_numerator"),leg.get("quantity_denominator")
        if type(numerator) is not int or type(denominator) is not int or numerator<=0 or denominator<=0:
            raise ValueError("Legal stock quantities require positive integer fractions")
        quantity=Fraction(numerator,denominator)
        quote=end_quotes[key]
        identity=_identity(quote)
        if identity!=_identity(leg):raise ValueError("Entitlement issuer/class differs from supplied quote")
        price,known=_quote(quote,day);clocks.append(known)
        if identity==old_id:
            if quantity!=1:raise ValueError("Retained parent must keep exactly one old share")
            retained+=1
        part=float(quantity)*price;value+=part
        rows.append(dict(security_id=key,issuer_cik=quote["issuer_cik"],share_class=quote["share_class"],
            quantity_numerator=numerator,quantity_denominator=denominator,observed_close=price,
            economic_stock_value=part,source_path=quote["source_path"],source_sha256=quote["source_sha256"]))
    if event["kind"]=="distribution" and (retained!=1 or len(legs)<2):
        raise ValueError("A distribution must retain its parent plus separate stock rights")
    if event["kind"]=="successor" and (len(legs)!=1 or retained or Fraction(legs[0]["quantity_numerator"],legs[0]["quantity_denominator"])!=1):
        raise ValueError("This successor input supports a distinct exact one-for-one security only")
    if event["kind"]=="successor" and _identity(legs[0])[1:]==old_id[1:]:
        raise ValueError("A changed label alone is not a different issuer or class")
    ordinary,known=_cash(ordinary_cash)
    if known is not None:clocks.append(known)
    consideration,known=_cash(cash_consideration)
    if known is not None:clocks.append(known)
    available=max(clocks)
    usable=available<=as_of
    total=(value+ordinary+consideration)/previous-1 if usable and ordinary is not None and consideration is not None else None
    return dict(event_id=event["event_id"],date=event["date"],previous_session=event["previous_session"],
        as_of=as_of.isoformat(),known_at=available.isoformat(),source_facts_available_by_asof=usable,
        previous_nominal_close=previous if usable else None,stock_value_per_previous_share=value if usable else None,
        ordinary_cash_per_previous_share=ordinary if usable else None,
        cash_consideration_per_previous_share=consideration if usable else None,
        gross_security_return=total,complete_return=total is not None,
        incomplete_reason=("facts_not_available_by_asof" if not usable else "cash_terms_unknown" if total is None else None),
        legs=rows if usable else [],legal_ratio_source=event["legal_ratio_source"],
        source_path=event["source_path"],source_sha256=event["source_sha256"],
        return_excludes_trading_costs_tax_and_cash_in_lieu=True,
        source_unit_and_historical_vintage_certified=False,account_cash_created=0.,broker_delivery_certified=False)


def compose_reviewed_successor_quotes(canonical_symbol, old_segment, new_segment, event, *, sessions, as_of):
    """Compose a reviewed 1:1 successor without pretending it is a ticker alias.

    Raw OHLCV is unchanged. Different issuer/class identity is kept in the
    receipt and the event is still required by an owning strategy account.
    This does not manufacture cash, total returns or historical feed vintage.
    """
    import numpy as np
    from backtest.loaders.base import validate_ohlc

    if not isinstance(canonical_symbol,str) or not canonical_symbol.endswith(".US") or event.get("kind")!="successor":
        raise ValueError("Successor composition requires a US canonical symbol and a successor event")
    expected=pd.DatetimeIndex(sessions)
    if (expected.empty or not expected.is_unique or not expected.is_monotonic_increasing or expected.tz is not None
            or not expected.equals(expected.normalize())):
        raise ValueError("Successor composition requires ordered actual market sessions")
    if _clock(as_of)<expected[-1].tz_localize("America/New_York")+pd.Timedelta(hours=17):
        raise ValueError("Successor composition cannot include future session quotes")
    boundary=_day(event["date"])
    if _day(old_segment["valid_to"])!=boundary or _day(new_segment["valid_from"])!=boundary:
        raise ValueError("Successor source boundaries must equal the legal processing session")
    parts=[];segments=[]
    for segment in (old_segment,new_segment):
        _source(segment);_identity(segment)
        start,end=_day(segment["valid_from"]),_day(segment["valid_to"])
        if start>=end:raise ValueError("Successor source interval is empty")
        frame=pd.read_csv(segment["source_path"],index_col=0,parse_dates=True,float_precision="round_trip")
        if (not isinstance(frame.index,pd.DatetimeIndex) or frame.index.tz is not None or not frame.index.is_unique
                or not frame.index.is_monotonic_increasing or not frame.index.equals(frame.index.normalize())
                or not {"open","high","low","close","volume"}.issubset(frame)):
            raise ValueError("Successor sources require unique daily OHLCV")
        part=frame.loc[(frame.index>=start)&(frame.index<end),["open","high","low","close","volume"]]
        if part.empty or not np.isfinite(part.to_numpy()).all() or not part.volume.ge(0).all():
            raise ValueError("Successor source observations are missing or invalid")
        validate_ohlc(part,strategy="raise")
        parts.append(part)
        segments.append(dict(provider_symbol=segment["provider_symbol"],security_id=segment["security_id"],
            issuer_cik=segment["issuer_cik"],share_class=segment["share_class"],valid_from=segment["valid_from"],valid_to=segment["valid_to"],
            source_path=segment["source_path"],source_sha256=segment["source_sha256"],selected_rows=len(part)))
    combined=pd.concat(parts)
    if not combined.index.equals(expected):raise ValueError("Successor sources do not cover the exact session grid; no fill is allowed")
    def quote(segment,day):
        known=day.tz_localize("America/New_York")+pd.Timedelta(hours=17)
        return {**segment,"date":str(day.date()),"known_at":known.isoformat()}
    prior=_day(event["previous_session"])
    stock=reviewed_event_return_components(event,previous_quote=quote(old_segment,prior),
        end_quotes={new_segment["security_id"]:quote(new_segment,boundary)},ordinary_cash={"status":"unknown"},
        cash_consideration={"status":"unknown"},sessions=expected,as_of=as_of)
    if not stock["source_facts_available_by_asof"]:raise ValueError("Successor terms are unavailable at the requested observation")
    return combined,dict(canonical_symbol=canonical_symbol,segments=segments,event_components=stock,
        price_source_values_preserved=True,identity_conversion_not_same_share_alias=True,
        cash_or_quantity_created=False,total_return_inputs_completed=False,
        requires_owning_account_action=True,production_eligible=False)
