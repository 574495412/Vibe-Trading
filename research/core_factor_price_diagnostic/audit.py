"""Independent scalar checks for two symbols, two dates and all eight scores."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.factors.registry import Registry

market = Path(sys.argv[1])
out = Path(sys.argv[2])
registry = Registry()
source = {symbol: pd.read_parquet(market / f"{symbol}_5m.parquet") for symbol in ("BTCUSDT", "ETHUSDT")}
checks = []
for day in (pd.Timestamp("2025-02-02", tz="UTC"), pd.Timestamp("2026-08-23", tz="UTC")):
    dates = pd.date_range(day - pd.Timedelta(days=33), day, freq="D")
    prices, volumes = {}, {}
    for symbol, frame in source.items():
        closes, sums = [], []
        for date in dates:
            expected = pd.date_range(date, periods=288, freq="5min")
            bars = frame.reindex(expected)
            if bars["close"].isna().any() or not bars["price_usable"].all():
                raise ValueError(f"invalid audit window: {symbol} {date}")
            closes.append(float(bars["close"].iloc[-1]))
            sums.append(float(np.sum(bars["volume"].to_numpy(dtype=float))))
        prices[symbol], volumes[symbol] = closes, sums
    close = pd.DataFrame(prices, index=dates)
    volume = pd.DataFrame(volumes, index=dates)
    p = close["ETHUSDT"].to_numpy()
    q = close["BTCUSDT"].to_numpy()
    v = volume["ETHUSDT"].to_numpy()
    r = np.log(p[-30:] / p[-31:-1])
    m = np.log(q[-30:] / q[-31:-1])
    residual = r - np.column_stack([np.ones(30), m]) @ np.linalg.lstsq(
        np.column_stack([np.ones(30), m]), r, rcond=None
    )[0]
    simple = p[-30:] / p[-31:-1] - 1
    std = np.std(simple, ddof=1)
    salience = np.abs(r - m) / (np.abs(r) + np.abs(m) + 0.1)
    ranks = np.array([np.sum(salience > item) + (np.sum(salience == item) + 1) / 2 for item in salience])
    weights = 0.7 ** ranks
    manual = {
        "core_crypto_breakout_recency_20": np.argmax(p[-20:]) - 9.5,
        "core_crypto_neg_abnormal_volume_30": -(v[-1] - np.mean(v[-31:-1])) / np.std(v[-31:-1], ddof=1),
        "core_crypto_neg_idio_vol_30": -np.std(residual, ddof=1),
        "core_crypto_neg_max_return_7": -np.max(r[-7:]),
        "core_crypto_neg_salience_30": -(np.sum(weights * r) / np.sum(weights) - np.mean(r)),
        "core_crypto_neg_second_moment_30": -np.mean(r ** 2),
        "core_crypto_neg_skew_30": -(30 / (29 * 28)) * np.sum(((simple - np.mean(simple)) / std) ** 3),
        "core_crypto_neg_upsemivar_30": -np.mean(np.maximum(r, 0) ** 2),
    }
    for factor, expected in manual.items():
        observed = float(registry.compute(factor, {"close": close, "volume": volume}).loc[day, "ETHUSDT"])
        if not np.isclose(observed, expected, rtol=1e-8, atol=1e-12):
            raise AssertionError((factor, day.isoformat(), observed, expected))
        checks.append({"factor": factor, "date": day.isoformat(), "symbol": "ETHUSDT",
                       "registry": observed, "independent_scalar": float(expected),
                       "absolute_difference": abs(observed - expected)})
day = pd.Timestamp("2026-08-23", tz="UTC")
dates = pd.date_range(day - pd.Timedelta(days=299), day, freq="D")
expected_bars = pd.date_range(dates[0], periods=len(dates) * 288, freq="5min")
price = {}
for symbol, frame in source.items():
    bars = frame.reindex(expected_bars)
    if bars["close"].isna().any() or not bars["price_usable"].all():
        raise ValueError(f"invalid long audit window: {symbol}")
    price[symbol] = bars["close"].to_numpy(dtype=float).reshape(-1, 288)[:, -1]
close = pd.DataFrame(price, index=dates)
raw = {"core_low_volatility_63": [], "core_path_efficiency_63": [],
       "core_risk_adjusted_momentum_252_21": []}
for symbol in close:
    p = close[symbol].to_numpy()
    returns = p[1:] / p[:-1] - 1
    vol = np.std(returns[-63:], ddof=1)
    raw["core_low_volatility_63"].append(vol)
    raw["core_path_efficiency_63"].append((p[-1] / p[-64] - 1) / np.sum(np.abs(returns[-63:])))
    raw["core_risk_adjusted_momentum_252_21"].append((p[-22] / p[-253] - 1) / vol)
for factor, values in raw.items():
    values = np.asarray(values)
    standardized = (values - np.mean(values)) / np.std(values, ddof=1)
    if factor == "core_low_volatility_63":
        standardized = -standardized
    expected = standardized[1]
    observed = float(registry.compute(factor, {"close": close}).loc[day, "ETHUSDT"])
    if not np.isclose(observed, expected, rtol=1e-8, atol=1e-12):
        raise AssertionError((factor, day.isoformat(), observed, expected))
    checks.append({"factor": factor, "date": day.isoformat(), "symbol": "ETHUSDT",
                   "registry": observed, "independent_scalar": float(expected),
                   "absolute_difference": abs(observed - expected)})
out.write_text(json.dumps({"checks": checks, "count": len(checks)}, indent=2, allow_nan=False) + "\n")
