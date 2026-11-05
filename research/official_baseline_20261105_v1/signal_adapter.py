"""Frozen BTC/ETH target weights for the official SignalEngine interface.

This is a signal adapter, not an account or execution engine. Sunday UTC
closes form Monday 00:05:30 UTC decisions. Tuesday-labelled signals allow the
official engine's one-bar shift to execute on Wednesday. The historical
daily files cannot establish a genuine contemporaneous publication clock.
"""

import pandas as pd


def _day(value):
    timestamp = pd.Timestamp(value)
    if timestamp.tz is not None:
        timestamp = timestamp.tz_convert("UTC").tz_localize(None)
    if timestamp != timestamp.normalize():
        raise ValueError("Evaluation boundaries must be UTC midnight dates")
    return timestamp


def execution_rebalance_mask(start_date="2025-01-01", end_date="2026-10-31"):
    """Explicit Wednesdays following in-window Monday formations.

    Do not use ``W-WED``: the official resolver uses resample(...).first(),
    which selects the first day of each Wednesday-ending bucket, usually
    Thursday. An explicit date list removes that ambiguity. January 1 is
    excluded because its Monday formation predates the evaluation window.
    """
    start, end = _day(start_date), _day(end_date)
    if end < start:
        raise ValueError("Evaluation end precedes start")
    return [
        (monday + pd.Timedelta(days=2)).date().isoformat()
        for monday in pd.date_range(start, end, freq="W-MON")
        if monday + pd.Timedelta(days=2) <= end
    ]


def _validate_panel(data_map):
    if len(data_map) != 2:
        raise ValueError("Exactly BTC/USDT and ETH/USDT are required")
    canonical = {}
    for symbol in data_map:
        normalized = symbol.upper().replace("-", "").replace("/", "")
        if normalized not in {"BTCUSDT", "ETHUSDT"}:
            raise ValueError("Unsupported symbol: " + symbol)
        if normalized in canonical:
            raise ValueError("Duplicate underlying symbol")
        canonical[normalized] = symbol
    reference = None
    for symbol, frame in data_map.items():
        if not isinstance(frame, pd.DataFrame) or "close" not in frame:
            raise ValueError("Each symbol requires a DataFrame with close")
        index = frame.index
        if not isinstance(index, pd.DatetimeIndex) or len(index) == 0:
            raise ValueError("A nonempty DatetimeIndex is required")
        if not index.is_unique or not index.is_monotonic_increasing:
            raise ValueError("Dates must be unique and ascending")
        # The official LocalFileLoader explicitly normalizes UTC to naive.
        # Native UTC indices are also accepted, without changing output labels.
        if index.tz is not None and str(index.tz) != "UTC":
            raise ValueError("Only UTC or official-loader UTC-naive labels are accepted")
        if not index.equals(index.normalize()):
            raise ValueError("Daily candles must be labelled at UTC midnight")
        if not index.equals(pd.date_range(index[0], index[-1], freq="D")):
            raise ValueError("Missing calendar days; do not compress the 28-day lookback")
        if reference is not None and not index.equals(reference):
            raise ValueError("BTC and ETH must have identical daily date labels")
        reference = index
        close = pd.to_numeric(frame["close"], errors="coerce")
        if close.isna().any() or not (close > 0).all() or not (close < float("inf")).all():
            raise ValueError("Close values must be finite and positive; no imputation")
    return reference


def formation_decisions(data_map, start_date="2025-01-01", end_date="2026-10-31"):
    """Return the frozen signal receipts without quantities or account math."""
    index = _validate_panel(data_map)
    start, end = _day(start_date), _day(end_date)
    naive = index.tz_localize(None) if index.tz is not None else index
    if naive[0] > start or naive[-1] < end:
        raise ValueError("Input does not cover the evaluation window")
    closes = {
        symbol: pd.Series(pd.to_numeric(frame["close"]).to_numpy(), index=naive)
        for symbol, frame in data_map.items()
    }
    receipts = []
    for execution in execution_rebalance_mask(start, end):
        execute = pd.Timestamp(execution)
        reference = execute - pd.Timedelta(days=3)
        lookback = reference - pd.Timedelta(days=28)
        if lookback not in naive:
            raise ValueError("Insufficient calendar warmup for first formation")
        scores = {symbol: float(values.loc[reference] / values.loc[lookback] - 1)
                  for symbol, values in closes.items()}
        # Compare prices directly to preserve the strict-positive rule at zero.
        weights = {symbol: 0.4 if values.loc[reference] > values.loc[lookback] else 0.0
                   for symbol, values in closes.items()}
        formation = execute - pd.Timedelta(days=2)
        receipts.append({
            "formation_day": formation.date().isoformat(),
            "formation_at_utc": formation.date().isoformat() + "T00:05:30+00:00",
            "reference_day": reference.date().isoformat(),
            "lookback_day": lookback.date().isoformat(),
            "signal_label": (execute - pd.Timedelta(days=1)).date().isoformat(),
            "execution_day": execution,
            "scores": scores,
            "weights": weights,
        })
    return receipts


class SignalEngine:
    """Three fixed modes; official engine alone sizes, trades and values."""

    def __init__(self, mode: str = "trend", start_date="2025-01-01", end_date="2026-10-31"):
        if mode not in {"trend", "matched_gross", "fixed80"}:
            raise ValueError("Unknown frozen mode")
        self.mode = mode
        self.start_date = start_date
        self.end_date = end_date

    def generate(self, data_map):
        receipts = formation_decisions(data_map, self.start_date, self.end_date)
        signals = {symbol: pd.Series(float("nan"), index=frame.index, dtype=float)
                   for symbol, frame in data_map.items()}
        for series in signals.values():
            series.iloc[0] = 0.0
        for row in receipts:
            gross = sum(row["weights"].values())
            for symbol, series in signals.items():
                label = pd.Timestamp(row["signal_label"])
                if series.index.tz is not None:
                    label = label.tz_localize("UTC")
                weight = row["weights"][symbol]
                if self.mode == "matched_gross":
                    weight = gross / 2
                elif self.mode == "fixed80":
                    weight = 0.4
                series.loc[label] = weight
        # Carry already-formed targets between weekly decisions. No prices,
        # missing dates or factor observations are filled by this operation.
        return {symbol: series.ffill() for symbol, series in signals.items()}
