"""Independent, bounded conformance audit for signal-time price versions.

The auditor reconstructs selections from the provided version rows without
importing the factor implementation. A pass says only that the supplied
outputs agree with the supplied records; it cannot establish identity,
publication times, version completeness, coherent adjustments, or returns.
This deliberately simple prototype has not been sized for a US-wide dataset.
"""
from __future__ import annotations

import json
import math
from numbers import Real

import numpy as np
import pandas as pd


_FIELDS = {"id", "price_date", "known_at", "revision_id", "state", "adjusted_close"}
_TRACE = {"signal_date", "id", "role", "price_date", "known_at", "revision_id", "value",
          "conflict_revision_ids_json", "reason"}
_ROLES = (("current", 0), ("recent", 21), ("old", 252))


def _missing(value):
    result = pd.isna(value)
    return bool(result) if isinstance(result, (bool, np.bool_)) else False


def _compare(actual, expected, field):
    if expected is None:
        if not _missing(actual):
            raise ValueError(f"as-of audit mismatch: {field}")
    elif isinstance(expected, pd.Timestamp):
        try:
            value = pd.Timestamp(actual)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"as-of audit mismatch: {field}") from exc
        if pd.isna(value) or value.tz is None or value != expected:
            raise ValueError(f"as-of audit mismatch: {field}")
    elif isinstance(expected, float):
        if not isinstance(actual, Real) or isinstance(actual, (bool, np.bool_)):
            raise ValueError(f"as-of audit mismatch: {field}")
        try:
            value = float(actual)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"as-of audit mismatch: {field}") from exc
        if not math.isfinite(value) or value != expected:
            raise ValueError(f"as-of audit mismatch: {field}")
    elif not isinstance(actual, str) or actual != expected:
        raise ValueError(f"as-of audit mismatch: {field}")


def audit_asof_signals(versions, calendar, eligible, signal_dates, scores, reasons, observations):
    """Recompute every trace row and score; fail closed on invalid inputs.

    The supplied calendar and membership must be audited separately. Future
    versions are excluded from each decision by their own available instant.
    Latest-time ties are unresolved, and missing/withdrawn prices do not fall
    back to an older version. Results are descriptive conformance only.
    """
    if (not isinstance(versions, pd.DataFrame) or not versions.columns.is_unique
            or set(versions.columns) != _FIELDS):
        raise ValueError("invalid version columns")
    if (not isinstance(calendar, pd.DatetimeIndex) or calendar.tz is None or not len(calendar)
            or calendar.hasnans or not calendar.is_unique or not calendar.is_monotonic_increasing
            or len(set(calendar.tz_convert("America/New_York").date)) != len(calendar)):
        raise ValueError("invalid calendar")
    if (not isinstance(eligible, pd.DataFrame) or not eligible.index.equals(calendar)
            or not eligible.columns.is_unique or not len(eligible.columns)
            or any(not isinstance(name, str) or not name for name in eligible.columns)
            or not all(pd.api.types.is_bool_dtype(x) for x in eligible.dtypes)
            or eligible.isna().to_numpy().any()):
        raise ValueError("invalid eligibility")
    if not isinstance(signal_dates, list):
        raise ValueError("signals must be an ordered list")
    signals = []
    for value in signal_dates:
        try:
            t = pd.Timestamp(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("invalid signal") from exc
        if pd.isna(t) or t.tz is None or t not in calendar:
            raise ValueError("invalid signal")
        signals.append(calendar[calendar.get_loc(t)])
    if len(set(signals)) != len(signals) or signals != sorted(signals):
        raise ValueError("duplicate or unordered signals")
    signal_index = pd.DatetimeIndex(signals, name=calendar.name) if signals else calendar[:0]
    for table in (scores, reasons):
        if (not isinstance(table, pd.DataFrame) or not table.index.equals(signal_index)
                or not table.columns.equals(eligible.columns)):
            raise ValueError("signal outputs must have exact labels")
    if (not isinstance(observations, pd.DataFrame) or not observations.columns.is_unique
            or set(observations.columns) != _TRACE or observations.duplicated(["signal_date", "id", "role"]).any()):
        raise ValueError("invalid or duplicate trace rows")
    expected_keys = {(t, name, role) for t in signals for name in eligible.columns for role, _ in _ROLES}
    observed = {(r.signal_date, r.id, r.role): r for r in observations.itertuples(index=False)}
    if len(observed) != len(observations) or set(observed) != expected_keys:
        raise ValueError("missing or extra trace rows")
    for field in ("price_date", "known_at"):
        if not isinstance(versions[field].dtype, pd.DatetimeTZDtype) or versions[field].isna().any():
            raise ValueError("version timestamps must be timezone-aware")
    if (not pd.api.types.is_numeric_dtype(versions.adjusted_close.dtype)
            or pd.api.types.is_bool_dtype(versions.adjusted_close.dtype)
            or pd.api.types.is_complex_dtype(versions.adjusted_close.dtype)):
        raise ValueError("invalid version price type")
    if (any(not isinstance(x, str) or not x for x in versions.id)
            or any(not isinstance(x, str) or not x for x in versions.revision_id)
            or any(x not in {"value", "missing", "withdrawn"} for x in versions.state)
            or not versions.id.isin(eligible.columns).all() or not versions.price_date.isin(calendar).all()
            or (versions.known_at < versions.price_date).any()
            or versions.loc[versions.state.isin(["missing", "withdrawn"]), "adjusted_close"].notna().any()):
        raise ValueError("invalid version metadata")
    # Independently identify the only price dates this audit will query, after
    # checking all input rows above. Do not prune revisions by known_at: one
    # price date can be queried under several different signal-time cutoffs.
    needed_dates = set()
    for signal in signals:
        location = calendar.get_loc(signal)
        for _, offset in _ROLES:
            if location >= offset:
                needed_dates.add(calendar[location - offset])
    selected_rows = versions.loc[versions.price_date.isin(needed_dates)]
    groups = {}
    for row in selected_rows.itertuples(index=False):
        groups.setdefault((row.id, row.price_date), []).append(row)
    checked = 0
    effective_signal_dates = 0
    ambiguous_ties = 0
    for t in signals:
        loc = calendar.get_loc(t)
        raw, expected_reasons = {}, {}
        for name in eligible.columns:
            endpoint_values = {}
            for role, offset in _ROLES:
                date = calendar[loc - offset] if loc >= offset else None
                matching = [] if date is None else [r for r in groups.get((name, date), ()) if r.known_at <= t]
                expected = {"price_date": date, "known_at": None, "revision_id": None,
                            "value": None, "conflict_revision_ids_json": None,
                            "reason": "warmup_missing" if date is None else "no_known_version"}
                if matching:
                    latest = max(r.known_at for r in matching)
                    selected = [r for r in matching if r.known_at == latest]
                    expected["known_at"] = latest
                    if len(selected) != 1:
                        expected["reason"] = "latest_timestamp_conflict"
                        expected["conflict_revision_ids_json"] = json.dumps(
                            sorted(r.revision_id for r in selected), ensure_ascii=False, separators=(",", ":"))
                    else:
                        row = selected[0]
                        expected["revision_id"] = row.revision_id
                        if row.state != "value":
                            expected["reason"] = row.state
                        elif _missing(row.adjusted_close):
                            expected["reason"] = "missing_price"
                        elif not math.isfinite(float(row.adjusted_close)) or row.adjusted_close <= 0:
                            expected["reason"] = "invalid_price"
                        else:
                            expected["value"] = float(row.adjusted_close)
                            expected["reason"] = "ok"
                actual = observed[(t, name, role)]
                for field, value in expected.items():
                    _compare(getattr(actual, field), value, f"{field} {t} {name} {role}")
                endpoint_values[role] = expected
                checked += 1
            if not eligible.at[t, name]:
                expected_reasons[name] = "ineligible"
                continue
            missing = [f"{role}:{endpoint_values[role]['reason']}" for role, _ in _ROLES
                       if endpoint_values[role]["reason"] != "ok"]
            if missing:
                expected_reasons[name] = ";".join(missing)
                continue
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                value = np.float64(endpoint_values["recent"]["value"]) / np.float64(endpoint_values["old"]["value"]) - 1
            if not math.isfinite(float(value)):
                expected_reasons[name] = "invalid_return"
                continue
            raw[name] = float(value)
            expected_reasons[name] = "raw_ok"
        try:
            mean = math.fsum(raw.values()) / len(raw) if raw else math.nan
            variance = math.fsum((v - mean) ** 2 for v in raw.values()) / (len(raw) - 1) if len(raw) > 1 else math.nan
            std = math.sqrt(variance) if math.isfinite(variance) and variance > 0 else math.nan
        except (OverflowError, ValueError):
            std = math.nan
        expected_scores = {name: (value - mean) / std for name, value in raw.items()} if math.isfinite(std) else {}
        for name in eligible.columns:
            expected = expected_scores.get(name)
            if expected is not None and not math.isfinite(expected):
                expected = None
            if expected_reasons[name] == "raw_ok":
                expected_reasons[name] = "ok" if expected is not None else "undefined_cross_section"
            if reasons.at[t, name] != expected_reasons[name]:
                raise ValueError("as-of audit mismatch: signal reason")
            got = scores.at[t, name]
            if expected is None:
                if not _missing(got):
                    raise ValueError("as-of audit mismatch: undefined score")
            else:
                try:
                    valid = (isinstance(got, Real) and not isinstance(got, (bool, np.bool_))
                             and math.isfinite(float(got))
                             and math.isclose(float(got), expected, rel_tol=1e-9, abs_tol=1e-10))
                except (TypeError, ValueError, OverflowError):
                    valid = False
                if not valid:
                    raise ValueError("as-of audit mismatch: score")
        if expected_scores:
            # The frozen portfolio sorts the *computed scores*, breaking
            # their ties by ID. Distinct raw returns can become the same
            # floating-point z-score, so strict raw ordering is not required.
            # A reversal, or differing scores for identical raw values,
            # however, cannot result from the same monotone transform.
            ranked_raw = sorted(expected_scores, key=lambda name: (-raw[name], name))
            for left, right in zip(ranked_raw, ranked_raw[1:]):
                a, b = float(scores.at[t, left]), float(scores.at[t, right])
                if a < b or (raw[left] == raw[right] and a != b):
                    raise ValueError("as-of audit mismatch: score order")
                if a == b and raw[left] != raw[right]:
                    # It could be a legitimate floating-point tie or a
                    # tampered score hidden by numeric comparison tolerance.
                    # It can change a top-k boundary, so do not issue PASS.
                    ambiguous_ties += 1
        finite_scores = [float(scores.at[t, name]) for name in expected_scores
                         if not _missing(scores.at[t, name]) and math.isfinite(float(scores.at[t, name]))]
        if len(finite_scores) >= 2 and len(set(finite_scores)) >= 2:
            effective_signal_dates += 1
    return {"signal_conformance": "pass" if effective_signal_dates and not ambiguous_ties else "unknown",
            "trace_conformance": "pass" if signals else "unknown",
            "effective_signal_dates": effective_signal_dates,
            "trace_rows_checked": checked, "distinct_raw_tie_pairs": ambiguous_ties,
            "source_completeness": "unknown", "publication_times": "unverified",
            "adjustment_coherence": "unverified", "account_performance": "not_evaluated"}
