"""Native input contract for public FINRA consolidated TRF/ADF daily volumes.

These are disseminated off-exchange trade volumes, not short interest or total
market trading. ShortVolume already INCLUDES ShortExemptVolume. Literal symbols
are not a historical CUSIP master. Original-byte/vintage proof is separate.
"""

from datetime import date
from decimal import Decimal
import re

import pandas as pd

HEADER = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market"
FRACTIONAL_EFFECTIVE = date(2026, 2, 23)


def finra_available_at(trade_date: str) -> pd.Timestamp:
    """Conservative modeled local day end+1hour, not certified first-seen."""
    day = date.fromisoformat(trade_date)
    return (pd.Timestamp(day) + pd.Timedelta(days=1, hours=1)).tz_localize("America/New_York").tz_convert("UTC")


def parse_consolidated_daily(raw: bytes, *, trade_date: str) -> dict:
    """Validate every original row and trailer before admitting a source day.

    Pre2026-02-23 fields must be integers; subsequent fields allow the reported
    six decimal places without rounding. Unknown rows never become zero flows.
    """
    day = date.fromisoformat(trade_date)
    if day < date(2018, 8, 1) or not raw or len(raw) > 8 * 1024**2:
        raise ValueError("Unsupported consolidated epoch, empty or oversized body")
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    if len(lines) < 2 or lines[0] != HEADER or not re.fullmatch(r"\d+", lines[-1]):
        raise ValueError("Exact consolidated header and numeric trailer required")
    if int(lines[-1]) != len(lines)-2:
        raise ValueError("Trailer/body row count mismatch")
    number = r"\d+" if day < FRACTIONAL_EFFECTIVE else r"\d+(?:\.\d{1,6})?"
    expected_day = day.strftime("%Y%m%d")
    rows, seen = [], set()
    for line in lines[1:-1]:
        values = line.split("|")
        if len(values) != 6 or values[0] != expected_day:
            raise ValueError("Exact source trade date and six fields required")
        _, symbol, short, exempt, total, markets = values
        if not 1 <= len(symbol) <= 14 or not re.fullmatch(r"[A-Za-z0-9./-]+", symbol) or symbol in seen:
            raise ValueError("Unique unmodified consolidated symbol required")
        seen.add(symbol)
        if any(not re.fullmatch(number, v) for v in [short, exempt, total]):
            raise ValueError("Unsupported reported volume precision or value")
        short_value, exempt_value, total_value = map(Decimal, [short, exempt, total])
        if not 0 <= exempt_value <= short_value <= total_value:
            raise ValueError("Require0<=exempt<=short<=total;no clipping")
        facilities = markets.split(",")
        if len(set(facilities)) != len(facilities) or not set(facilities) <= {"B", "Q", "N", "D"} or not markets:
            raise ValueError("Consolidated NMS TRF/ADF facilities required;ORF excluded")
        rows.append(dict(symbol=symbol, short_volume=short, short_exempt_volume=exempt,
                         total_volume=total, markets=markets))
    return dict(trade_date=trade_date, available_at=finra_available_at(trade_date).isoformat(),
                source_rows=len(rows), rows=rows,
                volume_schema="integer_pre20260223" if day < FRACTIONAL_EFFECTIVE else "reported_decimal_max6_post20260223",
                short_includes_exempt=True, market_scope="FINRA_consolidated_TRF_ADF_not_all_market",
                missing_symbol_is_unknown=True, historical_first_seen_certified=False)
