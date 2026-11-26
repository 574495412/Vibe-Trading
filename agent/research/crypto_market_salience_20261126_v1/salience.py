"""Weekly asset salience relative to a causal same-day reference return."""

import numpy as np
import pandas as pd


LOOKBACK = 7
THETA = 0.1
DELTA = 0.7


def negative_salience(close, benchmark):
    returns = close.pct_change(fill_method=None)
    results = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for end in range(LOOKBACK, len(close)):
        first = end - LOOKBACK + 1
        reference = benchmark.iloc[first:end + 1, 0]
        if reference.isna().any():
            continue
        block = returns.iloc[first:end + 1].dropna(axis=1)
        if block.empty:
            continue
        sigma = block.sub(reference, axis=0).abs().div(block.abs().add(reference.abs(), axis=0) + THETA)
        weights = DELTA ** sigma.rank(axis=0, method="average", ascending=False)
        results.loc[close.index[end], block.columns] = block.mean() - (weights * block).sum() / weights.sum()
    return results
