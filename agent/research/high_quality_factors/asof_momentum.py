"""Experimental 252/21 momentum from per-observation as-of price versions.

This component is wired only to a synthetic/unadmitted research fixture, not
an admission gate. It does not establish that versions are complete, truly
available at their stated times, consistently adjusted across dates, or tied
to permanent securities.
It must not be used as evidence that any real factor or account passed.
"""

from bisect import bisect_right
from dataclasses import dataclass
import json

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class AsOfMomentum:
    scores: pd.DataFrame
    reasons: pd.DataFrame
    observations: pd.DataFrame


def momentum_252_21_asof(versions: pd.DataFrame, calendar: pd.DatetimeIndex,
                         eligible: pd.DataFrame, signal_dates: list[pd.Timestamp]) -> AsOfMomentum:
    """Select each endpoint's latest version known at the signal close.

    ``versions`` has exactly ``id``, ``price_date``, ``known_at``,
    ``revision_id``, ``state`` and ``adjusted_close``. Price dates are exact
    session-close instants in ``calendar``. ``known_at`` is the asserted
    availability of that version, never earlier than its price-date close.
    State is ``value``, ``missing`` or ``withdrawn``. A newer missing or
    withdrawn record blocks older values. If two records share the latest
    known time, the endpoint is unresolved, even if the rows look identical;
    a later unique revision may resolve the ambiguity for later signals.

    ``eligible`` is an already causally derived, explicitly Boolean panel;
    this function cannot verify the underlying membership observations.
    The returned observations record selected revision IDs, times and reasons
    for current and two endpoint prices. A complete, trustworthy version
    stream and coherent adjusted-price vintages must be established upstream.
    """
    required = {"id", "price_date", "known_at", "revision_id", "state", "adjusted_close"}
    if not isinstance(versions, pd.DataFrame) or set(versions.columns) != required or not versions.columns.is_unique:
        raise ValueError("versions must contain exactly the required columns")
    if (not isinstance(calendar, pd.DatetimeIndex) or calendar.tz is None or not len(calendar)
            or calendar.hasnans or not calendar.is_unique or not calendar.is_monotonic_increasing
            or len(set(calendar.tz_convert("America/New_York").date)) != len(calendar)):
        raise ValueError("calendar must be unique, sorted, timezone-aware session closes")
    if (not isinstance(eligible, pd.DataFrame) or not eligible.index.equals(calendar)
            or not eligible.columns.is_unique or not len(eligible.columns)
            or any(not isinstance(name, str) or not name for name in eligible.columns)
            or not all(pd.api.types.is_bool_dtype(dtype) for dtype in eligible.dtypes)
            or eligible.isna().to_numpy().any()):
        raise ValueError("eligible must be an aligned explicit Boolean panel with permanent IDs")
    if not isinstance(signal_dates, list):
        raise ValueError("signal_dates must be a list of unique ordered calendar sessions")
    signals = []
    for value in signal_dates:
        try:
            stamp = pd.Timestamp(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("invalid signal instant") from exc
        if pd.isna(stamp) or stamp.tz is None or stamp not in calendar:
            raise ValueError("signal instants must be timezone-aware calendar sessions")
        signals.append(calendar[calendar.get_loc(stamp)])
    if len(set(signals)) != len(signals) or signals != sorted(signals):
        raise ValueError("signal dates must be unique and ordered")
    for name in ("price_date", "known_at"):
        if not isinstance(versions[name].dtype, pd.DatetimeTZDtype) or versions[name].isna().any():
            raise ValueError(f"{name} must contain timezone-aware nonmissing instants")
    if (not pd.api.types.is_numeric_dtype(versions.adjusted_close.dtype)
            or pd.api.types.is_bool_dtype(versions.adjusted_close.dtype)
            or pd.api.types.is_complex_dtype(versions.adjusted_close.dtype)):
        raise ValueError("adjusted_close must have a real numeric dtype")
    if (any(not isinstance(x, str) or not x for x in versions.id)
            or any(not isinstance(x, str) or not x for x in versions.revision_id)
            or any(not isinstance(x, str) or x not in {"value", "missing", "withdrawn"} for x in versions.state)
            or not versions.id.isin(eligible.columns).all()
            or not versions.price_date.isin(calendar).all()):
        raise ValueError("invalid version ID, revision, state or price date")
    if (versions.known_at < versions.price_date).any():
        raise ValueError("a closing-price version cannot be known before its close")
    if versions.loc[versions.state.isin(["missing", "withdrawn"]), "adjusted_close"].notna().any():
        raise ValueError("missing or withdrawn versions must not carry a price")

    # Validate the complete input above, including dates never queried. Only
    # then limit Python indexing to price dates used by a requested signal.
    # Retain *all* versions at those dates: each signal has its own cutoff.
    endpoint_dates = {calendar[pos - offset]
                      for signal in signals for pos in (calendar.get_loc(signal),)
                      for offset in (0, 21, 252) if pos >= offset}
    selected_versions = versions.loc[versions.price_date.isin(endpoint_dates)]
    grouped = {}
    for row in selected_versions.itertuples(index=False):
        key = (row.id, pd.Timestamp(row.price_date))
        grouped.setdefault(key, []).append(row)
    indexes = {}
    for key, rows in grouped.items():
        rows.sort(key=lambda r: pd.Timestamp(r.known_at).value)
        indexes[key] = ([pd.Timestamp(r.known_at).value for r in rows], rows)

    trace = []
    signal_index = pd.DatetimeIndex(signals, name=calendar.name) if signals else calendar[:0]
    raw = pd.DataFrame(np.nan, index=signal_index, columns=eligible.columns)
    reasons = pd.DataFrame("unavailable", index=signal_index, columns=eligible.columns, dtype=object)
    for signal in signal_index:
        pos = calendar.get_loc(signal)
        for name in eligible.columns:
            values = {}
            for role, lookback in (("current", 0), ("recent", 21), ("old", 252)):
                date = calendar[pos - lookback] if pos >= lookback else None
                selected_at, revision, conflicts, price = None, None, None, None
                reason = "warmup_missing" if date is None else "no_known_version"
                if date is not None and (name, date) in indexes:
                    times, rows = indexes[(name, date)]
                    count = bisect_right(times, signal.value)
                    if count:
                        selected_at = pd.Timestamp(rows[count - 1].known_at)
                        start = count - 1
                        while start and times[start - 1] == times[count - 1]:
                            start -= 1
                        if count - start > 1:
                            reason = "latest_timestamp_conflict"
                            conflicts = json.dumps(sorted(r.revision_id for r in rows[start:count]),
                                                   ensure_ascii=False, separators=(",", ":"))
                        else:
                            chosen = rows[count - 1]
                            revision = chosen.revision_id
                            if chosen.state != "value":
                                reason = chosen.state
                            elif pd.isna(chosen.adjusted_close):
                                reason = "missing_price"
                            elif not np.isfinite(chosen.adjusted_close) or chosen.adjusted_close <= 0:
                                reason = "invalid_price"
                            else:
                                price = float(chosen.adjusted_close)
                                reason = "ok"
                values[role] = (price, reason)
                trace.append({"signal_date": signal, "id": name, "role": role, "price_date": date,
                              "known_at": selected_at, "revision_id": revision, "value": price,
                              "conflict_revision_ids_json": conflicts, "reason": reason})
            if not eligible.at[signal, name]:
                reasons.at[signal, name] = "ineligible"
            else:
                missing = [f"{role}:{values[role][1]}" for role in ("current", "recent", "old")
                           if values[role][1] != "ok"]
                if missing:
                    reasons.at[signal, name] = ";".join(missing)
                else:
                    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                        value = np.float64(values["recent"][0]) / np.float64(values["old"][0]) - 1.0
                    if np.isfinite(value):
                        raw.at[signal, name] = value
                        reasons.at[signal, name] = "raw_ok"
                    else:
                        reasons.at[signal, name] = "invalid_return"
    with np.errstate(over="ignore", invalid="ignore"):
        mean = raw.mean(axis=1, skipna=True)
        std = raw.std(axis=1, ddof=1, skipna=True)
        valid_std = std.where(np.isfinite(std) & (std > 0))
        scores = raw.sub(mean, axis=0).div(valid_std, axis=0)
    scores = scores.where(np.isfinite(scores))
    for signal in signal_index:
        for name in eligible.columns:
            if reasons.at[signal, name] == "raw_ok":
                reasons.at[signal, name] = "ok" if pd.notna(scores.at[signal, name]) else "undefined_cross_section"
    observations = pd.DataFrame(trace, columns=["signal_date", "id", "role", "price_date", "known_at",
                                                "revision_id", "value", "conflict_revision_ids_json", "reason"])
    return AsOfMomentum(scores=scores, reasons=reasons, observations=observations)
