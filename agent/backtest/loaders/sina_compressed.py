"""Opt-in raw Sina static history using a reviewed AKShare decoder constant.

AKShare is an existing project dependency (MIT). Only its locally installed
literal decoder is loaded, with the reviewed bytes pinned below. No downloaded
JavaScript or factor endpoint is evaluated, and no price adjustment is applied.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

DECODER_SHA256 = "a42a1b100f70c858666ba74d9855a34e5b2a584c45e987e08eeaedf8d70b7167"
MAX_SOURCE_CHARS = 4 * 1024 * 1024
_WRAPPER = re.compile(r'\s*var\s+[A-Za-z_$][A-Za-z0-9_$]*\s*=\s*("(?:[^"\\]|\\.)*")\s*;\s*')
FIELDS = ["open", "high", "low", "close", "volume"]


def _decoder_literal():
    spec = importlib.util.find_spec("akshare")
    if spec is None or spec.origin is None:
        raise RuntimeError("Sina compressed history requires the existing AKShare dependency")
    source = Path(spec.origin).parent / "stock/cons.py"
    for node in ast.parse(source.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "zh_js_decode" for t in node.targets):
            decoder = ast.literal_eval(node.value)
            if not isinstance(decoder, str) or hashlib.sha256(decoder.encode()).hexdigest() != DECODER_SHA256:
                raise ValueError("AKShare decoder differs from reviewed bytes; explicit review required")
            return decoder
    raise ValueError("AKShare has no supported literal Sina decoder")


def _payload(raw):
    if not isinstance(raw, str) or len(raw) > MAX_SOURCE_CHARS:
        raise ValueError("Compressed source is missing or exceeds the size limit")
    match = _WRAPPER.fullmatch(raw)
    if match is None:
        raise ValueError("Compressed history must be exactly one quoted data assignment")
    value = json.loads(match.group(1))
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9+/]+", value):
        raise ValueError("Compressed history has an unsupported data alphabet")
    return value


def _decode_payload(value):
    import py_mini_racer

    # The downloaded object is passed as a JSON-encoded argument to the fixed
    # function, never as source code. Bound malformed compressed streams too.
    with py_mini_racer.MiniRacer() as context:
        context.eval(_decoder_literal(), timeout=3000, max_memory=64 * 1024 * 1024)
        return context.call("d", value, timeout=3000, max_memory=64 * 1024 * 1024)


def compressed_to_frame(raw, start_date, end_date):
    """Decode unchanged nominal OHLCV with strict axes; no filling or scaling.

    Zero/nonpositive/structurally invalid source prices remain visible here;
    the existing canonical loader boundary decides drop/reject behavior.
    """
    rows = _decode_payload(_payload(raw))
    if not isinstance(rows, list) or len(rows) > 100_000:
        raise ValueError("Compressed history did not decode to a bounded bar list")
    if not rows:
        return None
    if not all(isinstance(row, dict) and set(["date", *FIELDS]).issubset(row) for row in rows):
        raise ValueError("Compressed history has incomplete dated OHLCV fields")
    frame = pd.DataFrame(rows)
    dates = pd.DatetimeIndex(pd.to_datetime(frame["date"], utc=True, errors="raise")).tz_convert(None)
    if (dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing
            or not dates.equals(dates.normalize())):
        raise ValueError("Compressed history requires unique increasing UTC daily labels")
    frame = frame[FIELDS].astype("float64")
    frame.index = dates.rename("trade_date")
    if not np.isfinite(frame.to_numpy()).all() or frame.volume.lt(0).any():
        raise ValueError("Compressed history has nonfinite fields or negative volume")
    frame = frame.loc[(frame.index >= pd.Timestamp(start_date)) & (frame.index <= pd.Timestamp(end_date))]
    if frame.empty:
        return None
    frame.attrs.update(adjustment="raw", history_backend="sina_compressed_raw_v1", decoder_sha256=DECODER_SHA256)
    return frame
