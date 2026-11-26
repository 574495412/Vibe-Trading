"""Native model inputs:154 Registry alphas plus4 source price references.

Price references are model fields,not newly registered independent alphas.
No VWAP proxy,portfolio selection,targets or account returns are computed.
"""
import numpy as np
import pandas as pd

from backtest.loaders.cboe_vix import _calendar

KBAR = ("kmid", "klen", "kmid2", "kup", "kup2", "klow", "klow2", "ksft", "ksft2")
ROLLING = ("roc", "ma", "std", "beta", "rsqr", "resi", "max", "min", "qtlu", "qtld", "rank", "rsv",
           "imax", "imin", "imxd", "corr", "cord", "cntp", "cntn", "cntd", "sump", "sumn", "sumd",
           "vma", "vstd", "wvma", "vsump", "vsumn", "vsumd")
WINDOWS = (5, 10, 20, 30, 60)
PRICE_DELTA = {"roc", "cord", "cntp", "cntn", "cntd", "sump", "sumn", "sumd", "wvma"}
VOLUME_DELTA = {"cord", "vsump", "vsumn", "vsumd"}


def monthly_alpha158_inputs(ohlc, price, volume, blocked, eligible, registry, *, vwap=None):
    """Preserve the original completed-month-end sampling contract."""
    return _alpha158_inputs(ohlc, price, volume, blocked, eligible, registry, vwap=vwap, monthly_only=True)


def daily_alpha158_inputs(ohlc, price, volume, blocked, eligible, registry, *, vwap=None):
    """Same native inputs on explicit observed sessions, including midmonth.

    The caller supplies contemporaneous eligibility; this function never
    interpolates qualifications or substitutes a forecast/holding horizon.
    """
    return _alpha158_inputs(ohlc, price, volume, blocked, eligible, registry, vwap=vwap, monthly_only=False)


def _alpha158_inputs(ohlc, price, volume, blocked, eligible, registry, *, vwap, monthly_only):
    calendar = _calendar(price.index)
    if price.empty or not price.columns.is_unique or set(ohlc) != {"open", "high", "low", "close"}:
        raise ValueError("Four nominal OHLC fields and nonempty unique stocks required")
    panels = [*ohlc.values(), volume, blocked] + ([] if vwap is None else [vwap])
    if any(not p.index.equals(price.index) or not p.columns.equals(price.columns) for p in panels):
        raise ValueError("Exact daily OHLC/price/volume/event axes required")
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(d) for d in blocked.dtypes):
        raise ValueError("Known boolean event boundaries required")
    dates = eligible.index
    if (not isinstance(dates, pd.DatetimeIndex) or dates.empty or not dates.is_unique
            or not dates.is_monotonic_increasing or not dates.isin(price.index).all()
            or not eligible.columns.equals(price.columns) or eligible.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(d) for d in eligible.dtypes)):
        raise ValueError("Aligned boolean as-of eligibility required")
    if monthly_only:
        for day in dates:
            sessions = calendar.sessions_in_range(day.to_period("M").start_time, day.to_period("M").end_time.normalize())
            if day != sessions[-1]:
                raise ValueError("Only completed actual monthly endpoints admitted")
    valid = np.isfinite(price) & price.gt(0)
    for field in ohlc.values():
        valid &= np.isfinite(field) & field.gt(0)
    tolerance = ohlc["high"] * 1e-10
    valid &= ohlc["high"].ge(ohlc["low"])
    for field in ["open", "close"]:
        valid &= ohlc[field].le(ohlc["high"] + tolerance) & ohlc[field].ge(ohlc["low"] - tolerance)
    ratio = price / ohlc["close"]
    daily = {key: (value * ratio).where(valid) for key, value in ohlc.items()}
    daily["close"] = price.where(valid)
    daily["volume"] = volume.where(np.isfinite(volume) & volume.ge(0))
    if vwap is None:
        daily["vwap"] = price * np.nan
    else:
        actual = np.isfinite(vwap) & vwap.gt(0) & vwap.le(ohlc["high"] + tolerance) & vwap.ge(ohlc["low"] - tolerance)
        daily["vwap"] = (vwap * ratio).where(valid & actual)
    complete_cache = {}

    def support(columns, stem, window):
        result = pd.DataFrame(True, index=price.index, columns=price.columns)
        event_span = window
        for column in columns:
            span = window + int((column == "close" and stem in PRICE_DELTA) or (column == "volume" and stem in VOLUME_DELTA))
            key = (column, span)
            if key not in complete_cache:
                complete_cache[key] = daily[column].notna().rolling(span, min_periods=span).sum().eq(span)
            result &= complete_cache[key]
            event_span = max(event_span, span)
        # Crossing a known nonordinary boundary is UNKNOWN,never bridged.
        result &= blocked.astype(int).rolling(event_span, min_periods=event_span).sum().eq(0)
        return result.reindex(dates) & eligible

    result = {}
    for stem in KBAR:
        identifier = "qlib158_" + stem
        columns = registry.get(identifier).meta["columns_required"]
        result[stem.upper()] = registry.compute(identifier, daily).reindex(dates).where(support(columns, stem, 1))
    for field in ["open", "high", "low", "vwap"]:
        result[field.upper() + "0"] = (daily[field] / daily["close"]).reindex(dates).where(support([field, "close"], "price", 1))
    for stem in ROLLING:
        for window in WINDOWS:
            identifier = "qlib158_" + stem + str(window)
            columns = registry.get(identifier).meta["columns_required"]
            result[stem.upper() + str(window)] = registry.compute(identifier, daily).reindex(dates).where(support(columns, stem, window))
    assert len(result) == 158
    return {name: frame.where(np.isfinite(frame)) for name, frame in result.items()}
