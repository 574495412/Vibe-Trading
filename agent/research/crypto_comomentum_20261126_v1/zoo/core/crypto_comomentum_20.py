"""Momentum-sleeve peer crowding measured on BTC-adjusted daily returns."""

import numpy as np


__alpha_meta__ = {
    "id": "core_crypto_comomentum_20",
    "theme": ["momentum", "reversal"],
    "formula_latex": r"(2\,\mathrm{pct}(R_{20})-1)(1-2\,\mathrm{midrank}(\bar\rho_{30}))",
    "columns_required": ["close"],
    "extras_required": ["members"],
    "universe": ["crypto", "futures"],
    "frequency": ["1d"],
    "decay_horizon": 5,
    "min_warmup_bars": 91,
    "stage": "research",
}

BTC = "BTC/USDT:USDT"


def beta_residual(returns):
    market = returns[BTC]
    rolling_variance = market.rolling(60).var().shift(1)
    beta = returns.rolling(60).cov(market).shift(1).div(
        rolling_variance.where(rolling_variance > 0), axis=0,
    )
    intercept = returns.rolling(60).mean().shift(1) - beta.mul(
        market.rolling(60).mean().shift(1), axis=0,
    )
    return returns - intercept - beta.mul(market, axis=0)


def peer_correlation(history):
    centered = history - history.mean()
    normalized = centered.div(np.sqrt(centered.pow(2).sum()))
    count = len(normalized.columns)
    # Column unit vectors give the same average as an explicit correlation matrix.
    return (normalized.T.dot(normalized.sum(axis=1)) - 1) / (count - 1)


def compute(panel):
    close = panel["close"]
    residual = beta_residual(np.log(close).diff())
    residual = residual.drop(columns=BTC)
    close = close.drop(columns=BTC)
    momentum = close.div(close.shift(20)) - 1
    score = momentum.reindex(columns=panel["close"].columns) * np.nan
    for position in range(29, len(momentum)):
        date = momentum.index[position]
        values = momentum.loc[date]
        history = residual.iloc[position - 29:position + 1]
        ascending = values.where(
            panel["members"].loc[date].eq(1) & history.notna().all() & history.std().gt(0),
        ).dropna().sort_values(kind="stable")
        sleeve_size = len(ascending) // 4
        if sleeve_size < 8:
            continue
        direction = ascending.rank(pct=True) * 2 - 1
        for sleeve in (ascending.index[:sleeve_size], ascending.index[-sleeve_size:]):
            correlation = peer_correlation(history[sleeve])
            crowding = (correlation.rank() - 0.5) / sleeve_size
            score.loc[date, sleeve] = direction[sleeve] * (1 - 2 * crowding)
    return score
