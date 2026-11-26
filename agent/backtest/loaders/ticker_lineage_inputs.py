"""Explicit same-share US ticker lineage for historical quote preparation.

This local adapter joins dated source pieces, not positions. It never applies
merger consideration, changes quantities, creates cash or fills missing bars.
Publication/issuer/class/currency declarations require separate source review.
"""
from decimal import Decimal
import hashlib
from pathlib import Path
import re

import numpy as np
import pandas as pd

from backtest.loaders.base import validate_ohlc

FIELDS = ("open", "high", "low", "close", "volume")


def _day(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is not None or stamp != stamp.normalize():
        raise ValueError("Lineage boundaries require timezone-naive daily session labels")
    return stamp


def compose_ticker_lineage(canonical_symbol, segments, expected_sessions):
    """Load hashed CSV pieces and return unchanged observations plus provenance.

    Intervals are [valid_from, valid_to). A new ticker piece needs a timezone-
    aware notice strictly before its supplied 09:30 New York effective open.
    Only quantity_ratio=1 and one declared CIK/share class/USD currency are
    supported. This is not a general corporate-action or execution adapter.
    """
    if not isinstance(canonical_symbol, str) or not canonical_symbol.endswith(".US"):
        raise ValueError("Require an explicit US canonical research symbol")
    if not segments:
        raise ValueError("Require explicit dated source segments")
    expected = pd.DatetimeIndex(expected_sessions)
    if (not len(expected) or expected.tz is not None or not expected.is_unique
            or not expected.is_monotonic_increasing or not expected.equals(expected.normalize())):
        raise ValueError("Require unique increasing timezone-naive daily session labels")
    identity, previous_end, parts, evidence = None, None, [], []
    for number, segment in enumerate(segments):
        start, end = _day(segment["valid_from"]), _day(segment["valid_to"])
        if start >= end or (previous_end is not None and start != previous_end):
            raise ValueError("Source intervals must be positive, ordered and contiguous")
        previous_end = end
        cik = str(segment["issuer_cik"])
        share_class, currency = segment["share_class"], segment["quote_currency"]
        if not re.fullmatch(r"[0-9]{10}", cik) or int(cik) <= 0 or not share_class or currency != "USD":
            raise ValueError("Require explicit CIK, share class and USD quote declarations")
        declared = cik, share_class, currency
        if identity is not None and declared != identity:
            raise ValueError("Ticker lineage cannot change issuer, share class or quote currency")
        identity = declared
        ratio = segment["quantity_ratio"]
        if isinstance(ratio, bool) or Decimal(str(ratio)) != 1:
            raise ValueError("Quantity-changing actions require the owning corporate-action contract")
        provider = segment["provider_symbol"]
        if not isinstance(provider, str) or not provider.endswith(".US"):
            raise ValueError("Require the actual provider-side US ticker")
        if number:
            known, opened = (pd.Timestamp(segment[name]) for name in ("notice_known_at", "effective_open"))
            if pd.isna(known) or pd.isna(opened) or known.tzinfo is None or opened.tzinfo is None or known >= opened:
                raise ValueError("Ticker notice must be timezone aware and known strictly before effective open")
            local = opened.tz_convert("America/New_York")
            if (start not in expected or pd.Timestamp(local.date()) != start
                    or (local.hour, local.minute, local.second, local.microsecond, local.nanosecond) != (9, 30, 0, 0, 0)):
                raise ValueError("New source must begin on its declared New York market-open session")
            if not segment.get("notice_source"):
                raise ValueError("Require an original notice reference")
        path = Path(segment["source_path"])
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if checksum != segment["source_sha256"]:
            raise ValueError("Source bytes differ from the declared hash")
        frame = pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")
        if (not isinstance(frame.index, pd.DatetimeIndex) or frame.index.tz is not None
                or not frame.index.is_unique or not frame.index.is_monotonic_increasing
                or not frame.index.equals(frame.index.normalize()) or not set(FIELDS).issubset(frame)):
            raise ValueError("Source has malformed daily OHLCV axes or fields")
        part = frame.loc[(frame.index >= start) & (frame.index < end), list(FIELDS)].copy()
        if part.empty:
            raise ValueError("Every declared source interval must contribute actual observations")
        if not part.index.isin(expected).all():
            raise ValueError("Source has rows outside the supplied market-session contract")
        if not np.isfinite(part.to_numpy(dtype=float)).all() or not part.volume.ge(0).all():
            raise ValueError("Source has missing or invalid OHLCV observations")
        validate_ohlc(part, strategy="raise")
        parts.append(part)
        evidence.append(dict(provider_symbol=provider, valid_from=str(start.date()), valid_to=str(end.date()),
            source_path=str(path), source_sha256=checksum, selected_rows=len(part)))
    combined = pd.concat(parts)
    if not combined.index.equals(expected):
        missing = expected.difference(combined.index)
        raise ValueError(f"Lineage does not cover exactly the expected sessions; {len(missing)} missing, no filling allowed")
    combined.attrs.update(canonical_symbol=canonical_symbol, issuer_cik=identity[0],
                          share_class_declaration=identity[1], quote_currency_declaration=identity[2])
    return combined, dict(canonical_symbol=canonical_symbol, segments=evidence,
        source_values_preserved=True, quantity_or_cash_actions_applied=False,
        original_notice_facts_require_external_review=True)
