"""Estimate the fixed peer relationship using only matured daily returns."""

import numpy as np
import pandas as pd


def signals(panel):
    close = panel["close"]
    changes = np.log(close / close.shift(1))
    btc = close.columns.get_loc("BTC/USDT:USDT")
    changes = changes.to_numpy()
    admitted = panel["members"].eq(1).to_numpy()
    momentum = np.full(close.shape, np.nan)
    peer = momentum.copy()
    for index in range(61, len(close)):
        if not admitted[index].any():
            continue
        past = changes[index - 60:index]
        latest = changes[index]
        anchor = past[:, btc]
        if not np.isfinite(anchor).all() or not np.isfinite(latest[btc]):
            continue
        names = admitted[index] & np.isfinite(past).all(axis=0) & np.isfinite(latest)
        names[btc] = False
        if names.sum() < 6:
            continue
        market = anchor - anchor.mean()
        variance = market @ market
        if variance <= 0:
            continue
        data = past[:, names]
        data = data - data.mean(axis=0)
        beta = market @ data / variance
        fit_residuals = data - np.outer(market, beta)
        norms = np.linalg.norm(fit_residuals, axis=0)
        valid = norms > 0
        positions = np.flatnonzero(names)[valid]
        if len(positions) < 6:
            continue
        estimate = latest[positions] - latest[btc] * beta[valid]
        standardized = fit_residuals[:, valid] / norms[valid]
        similarity = standardized.T @ standardized
        np.fill_diagonal(similarity, -np.inf)
        first_five = np.argsort(-similarity, axis=1, kind="stable")[:, :5]
        sufficient = np.take_along_axis(similarity, first_five, axis=1).min(axis=1) > 0
        momentum[index, positions[sufficient]] = estimate[sufficient]
        peer[index, positions[sufficient]] = estimate[first_five[sufficient]].mean(axis=1)
    return tuple(pd.DataFrame(x, index=close.index, columns=close.columns) for x in (momentum, peer))
