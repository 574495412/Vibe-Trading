"""Weekly, decision-time cross-sectional residual of crypto taker flow."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype

__alpha_meta__ = {
    "id": "core_crypto_residual_taker_flow_7",
    "nickname": "加密七日主动流残差",
    "theme": ["microstructure", "volume"],
    "formula_latex": r"\operatorname{resid}_{CS}(2\sum B/\sum Q-1\sim 1+C_t/C_{t-7}-1)",
    "columns_required": ["close"],
    "extras_required": ["flow_7", "return_7", "universe_mask", "window_end_at", "feature_available_at", "universe_available_at"],
    "universe": ["crypto"],
    "frequency": ["1w"],
    "decay_horizon": 1,
    "min_warmup_bars": 0,
    "stage": "validated",
    "notes": (
        "Rows are the actual weekly Monday 00:05 UTC decision timestamps, not Sunday "
        "candle labels. Inputs flow_7 and return_7 must be derived from the seven "
        "completed UTC candles and eight consecutive closes ending at window_end_at "
        "Monday 00:00. The explicit feature and universe availability timestamps must "
        "be no later than the decision. The supplied universe mask controls OLS "
        "estimation itself, not merely its output. At least ten valid selected assets "
        "and nondegenerate return variance are required; missing and outside-pool "
        "scores stay unknown. prepare_weekly_panel is a causal adapter for daily "
        "data, but its availability timestamps are inputs and are not independently "
        "certified. Exchange-specific taker flow and the universe are proxies; "
        "historical data were repeatedly viewed. The pre-registered seven-day test "
        "passed Vibe's historical five-random strict classification and FactorLibrary "
        "evaluation. In a post-hoc 1000-random sensitivity the test alpha t was 1.98; "
        "rank correlation to the original flow was 0.84-0.90 and recent residual "
        "association after controls was near zero. The one-day secondary horizon "
        "did not pass, and costed long-only returns were negative in the latest period. "
        "The validated stage covers the specified historical factor statistic only; "
        "it does not establish independent alpha, live tradability, or production approval."
    ),
}


def _validate_decisions(index: pd.Index) -> pd.DatetimeIndex:
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != 'UTC':
        raise ValueError('decision index must be UTC-aware')
    if not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError('decision index must be unique and increasing')
    if any(index.weekday != 0) or any(index != index.normalize()+pd.Timedelta(minutes=5)):
        raise ValueError('decisions must be Monday 00:05 UTC')
    return index


def _aligned(reference: pd.DataFrame, *frames: pd.DataFrame) -> None:
    for frame in frames:
        if not isinstance(frame, pd.DataFrame) or not frame.index.equals(reference.index) or not frame.columns.equals(reference.columns):
            raise ValueError('all factor inputs must have identical index and columns')


def _validate_inputs(close, flow, returns, universe, window_end, feature_available, universe_available):
    if not isinstance(close, pd.DataFrame) or not close.columns.is_unique:
        raise ValueError('close must be a DataFrame with unique symbols')
    idx = _validate_decisions(close.index)
    _aligned(close, flow, returns, universe, window_end, feature_available, universe_available)
    if not all(is_bool_dtype(dtype) for dtype in universe.dtypes):
        raise ValueError('universe_mask columns must have boolean dtype')
    for frame in (window_end, feature_available, universe_available):
        if not all(isinstance(dtype, pd.DatetimeTZDtype) for dtype in frame.dtypes):
            raise ValueError('availability inputs must have timezone-aware columns')
    selected = universe.fillna(False).astype(bool)
    for ts in idx[selected.any(axis=1)]:
        names = selected.columns[selected.loc[ts]]
        expected_end = ts.normalize()
        end = window_end.loc[ts, names]
        ftime = feature_available.loc[ts, names]
        utime = universe_available.loc[ts, names]
        if end.isna().any() or not end.eq(expected_end).all():
            raise ValueError('selected assets require seven-day window ending Monday 00:00 UTC')
        if ftime.isna().any() or (ftime > ts).any() or (ftime < expected_end).any():
            raise ValueError('feature availability must be between candle completion and decision')
        if utime.isna().any() or (utime > ts).any():
            raise ValueError('universe must be available no later than decision')
    return selected


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel['close']
    flow, returns, universe = panel['flow_7'], panel['return_7'], panel['universe_mask']
    selected = _validate_inputs(close, flow, returns, universe, panel['window_end_at'],
                                panel['feature_available_at'], panel['universe_available_at'])
    result = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for ts in close.index[selected.any(axis=1)]:
        symbols = selected.columns[selected.loc[ts]]
        pairs = pd.DataFrame({'flow': flow.loc[ts].reindex(symbols),
                              'return': returns.loc[ts].reindex(symbols),
                              'close': close.loc[ts].reindex(symbols)}).dropna()
        pairs = pairs[np.isfinite(pairs['flow']) & pairs['flow'].between(-1,1)
                      & np.isfinite(pairs['return']) & pairs['return'].gt(-1)
                      & np.isfinite(pairs['close']) & pairs['close'].gt(0)]
        if len(pairs) < 10 or pairs['return'].var(ddof=0) <= 1e-12:
            continue
        design = np.column_stack([np.ones(len(pairs)), pairs['return'].to_numpy()])
        coef, _, rank, _ = np.linalg.lstsq(design, pairs['flow'].to_numpy(), rcond=None)
        if rank == 2:
            result.loc[ts, pairs.index] = pairs['flow'].to_numpy()-design@coef
    return result


def prepare_weekly_panel(daily: dict[str, pd.DataFrame], universe: pd.DataFrame,
                         feature_available: pd.DataFrame, universe_available: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Build weekly features from completed daily bars, retaining all gaps as unknown.

    Availability timestamps are supplied by the caller. They are never inferred from
    a candle label or asserted to match a provider's actual historical publication.
    """
    close = daily['close']
    if not isinstance(close, pd.DataFrame) or not isinstance(close.index, pd.DatetimeIndex) or str(close.index.tz) != 'UTC':
        raise ValueError('daily close must be a UTC DataFrame')
    if not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError('daily index and columns must be unique and increasing')
    if not close.index.equals(close.index.normalize()) or (len(close.index)>1 and not (close.index[1:]-close.index[:-1]==pd.Timedelta(days=1)).all()):
        raise ValueError('daily input must use a complete UTC-midnight grid')
    quote, buy = daily['quote_volume'], daily['taker_buy_quote_volume']
    _aligned(close, quote, buy)
    _validate_decisions(universe.index)
    _aligned(universe, feature_available, universe_available)
    if not universe.columns.equals(close.columns):
        raise ValueError('daily and decision symbol columns must match')
    valid = np.isfinite(quote) & np.isfinite(buy) & quote.gt(0) & buy.ge(0) & buy.le(quote)
    q = quote.where(valid).rolling(7,min_periods=7).sum()
    b = buy.where(valid).rolling(7,min_periods=7).sum()
    flow = 2*b.div(q)-1
    usable_close = close.where(np.isfinite(close) & close.gt(0))
    returns = usable_close.div(usable_close.shift(7)).sub(1).where(usable_close.notna().rolling(8,min_periods=8).sum().eq(8))
    labels = universe.index-pd.Timedelta(days=1,minutes=5)
    def align(frame):
        return frame.reindex(labels).set_axis(universe.index)
    weekly_close = align(usable_close)
    end = pd.DataFrame({s:pd.Series(universe.index.normalize(),index=universe.index) for s in close.columns})
    return {'close': weekly_close, 'flow_7': align(flow), 'return_7': align(returns),
            'universe_mask': universe.copy(), 'window_end_at': end,
            'feature_available_at': feature_available.copy(), 'universe_available_at': universe_available.copy()}
