"""Local research extensions for causal horizon and regime factor experiments.

These functions produce labels, weights and scores, never portfolio returns.
Account evidence belongs to the native SignalEngine/backtest workflow.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.factors.factor_analysis_core import compute_ic_series


def validate_panel(frame: pd.DataFrame) -> None:
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.empty:
        raise ValueError("Require a nonempty DatetimeIndex panel")
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing or not frame.columns.is_unique:
        raise ValueError("Require unique sorted dates and unique assets")
    if np.isinf(frame.to_numpy(dtype=float)).any():
        raise ValueError("Infinite observations are unsupported")


def forward_labels(prices: pd.DataFrame, horizon: int, events=()) -> pd.DataFrame:
    """Close t to close t+h labels; require every intervening price.

    Corporate actions other than ordinary dividends/splits censor the whole
    affected window. This is a diagnostic exclusion, not an executable exit.
    """
    validate_panel(prices)
    if not isinstance(horizon, int) or isinstance(horizon, bool) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    valid = prices.gt(0) & prices.notna()
    complete = valid.rolling(horizon + 1, min_periods=horizon + 1).sum().shift(-horizon).eq(horizon + 1)
    labels = prices.shift(-horizon).div(prices).sub(1).where(complete)
    for event in events:
        symbol = event["symbol"]
        if symbol not in labels or event["kind"] in {"dividend", "split"}:
            continue
        # This also handles an event dated on a non-session without silently
        # assigning it to a different holding interval.
        day = pd.Timestamp(event["date"])
        ends = pd.Series(prices.index, index=prices.index).shift(-horizon)
        labels.loc[(prices.index < day) & ends.ge(day), symbol] = np.nan
    return labels


def market_states(prices: pd.Series) -> pd.DataFrame:
    """Observed 200-session trend and 21-session risk; unavailable stays NA."""
    validate_panel(prices.to_frame())
    clean = prices.where(prices.gt(0))
    out = pd.DataFrame({
        "close": clean,
        "ma200": clean.rolling(200, min_periods=200).mean(),
        "return21": clean.div(clean.shift(21)).sub(1),
        "volatility21": clean.pct_change(fill_method=None).rolling(21, min_periods=21).std() * np.sqrt(252),
    })
    known = out.notna().all(axis=1)
    risk = out.close.lt(out.ma200) | out.volatility21.gt(0.20)
    out["state"] = pd.Series(pd.NA, index=out.index, dtype="string")
    out.loc[known, "state"] = np.where(risk[known], "risk", np.where(out.return21[known].gt(0), "trend", "range"))
    return out


def decision_calendar(index: pd.DatetimeIndex, start: str, horizon: int) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Trade on every h-th session from start; decide at prior session close."""
    if horizon < 1 or not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError("Invalid trading calendar or horizon")
    first = int(index.searchsorted(pd.Timestamp(start)))
    if first < 1 or first >= len(index):
        raise ValueError("Require a preceding decision session and an evaluation session")
    positions = np.arange(first, len(index), horizon)
    # Do not initiate/rebalance at the terminal close-out session.
    positions = positions[positions < len(index) - 1]
    return index[positions - 1], index[positions]


def equal_rank_blend(scores: dict[str, pd.DataFrame], names: list[str]) -> pd.DataFrame:
    """Strict common coverage: a missing component cannot become zero alpha."""
    first = scores[names[0]]
    total = first * 0.0
    for name in names:
        frame = scores[name]
        if not frame.index.equals(first.index) or not frame.columns.equals(first.columns):
            raise ValueError("Score axes must align exactly")
        total = total + frame.rank(axis=1, pct=True) / len(names)
    return total


def causal_regime_weights(
    scores: dict[str, pd.DataFrame], labels: pd.DataFrame, states: pd.Series,
    decisions: pd.DatetimeIndex, horizon: int, *, window: int = 504, min_samples: int = 6,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Positive mean-IC weights from completed, nonoverlapping past labels.

    At decision position t a label from s is usable only if s+h < t.
    The extra session is a conservative information embargo. Sampling is
    anchored to the first decision and independent of future data length.
    Rare regimes fall back to global IC; state estimates shrink by n/(n+12).
    An all-zero weight row explicitly requests the caller's fixed fallback.
    """
    validate_panel(labels)
    if horizon < 1 or window < 1 or min_samples < 2 or not len(decisions):
        raise ValueError("Invalid learner parameters")
    if not decisions.is_unique or not decisions.is_monotonic_increasing:
        raise ValueError("Decisions must be unique and chronological")
    if not states.index.equals(labels.index):
        raise ValueError("State and label axes must align")
    names = sorted(scores)
    common = labels.notna()
    for frame in scores.values():
        if not frame.index.equals(labels.index) or not frame.columns.equals(labels.columns):
            raise ValueError("Factor and label axes must align")
        validate_panel(frame)
        common &= frame.notna()
    ic = pd.DataFrame({name: compute_ic_series(frame.where(common), labels.where(common)) for name, frame in scores.items()})
    positions = labels.index.get_indexer(decisions)
    if (positions < 0).any():
        raise ValueError("Decision outside label calendar")
    sample_positions = np.arange(positions[0], len(labels), horizon)
    weights = pd.DataFrame(0.0, index=decisions, columns=names)
    logs = []
    for date, pos in zip(decisions, positions, strict=True):
        usable = sample_positions[(sample_positions + horizon < pos) & (sample_positions >= pos - window)]
        past = ic.reindex(labels.index[usable]).dropna(how="any")
        same = past.loc[states.reindex(past.index).eq(states.at[date]).fillna(False)]
        reason = "fixed_fallback_insufficient_history"
        if len(past) >= min_samples and pd.notna(states.at[date]):
            estimate = past.mean()
            reason = "global_ic"
            if len(same) >= 4:
                shrink = len(same) / (len(same) + 12)
                estimate = shrink * same.mean() + (1 - shrink) * estimate
                reason = "state_shrunk_ic"
            positive = estimate.clip(lower=0)
            if positive.sum() > 0:
                weights.loc[date] = positive / positive.sum()
            else:
                reason = "fixed_fallback_no_positive_ic"
        logs.append({
            "date": date, "state": states.at[date], "samples": len(past), "same_state_samples": len(same),
            "last_observation": past.index[-1] if len(past) else pd.NaT,
            "last_label_end": labels.index[labels.index.get_loc(past.index[-1]) + horizon] if len(past) else pd.NaT,
            "reason": reason,
        })
    return weights, pd.DataFrame(logs).set_index("date")


def apply_weights(scores: dict[str, pd.DataFrame], weights: pd.DataFrame, fallback: pd.DataFrame) -> pd.DataFrame:
    """Decision-date scores only; inactive missing components do not poison rows."""
    out = fallback.reindex(weights.index).copy()
    ranks = {name: frame.rank(axis=1, pct=True) for name, frame in scores.items()}
    for date, row in weights.iterrows():
        active = row[row.gt(0)]
        if active.empty:
            continue
        result = out.loc[date] * 0.0
        for name, weight in active.items():
            result = result + weight * ranks[name].loc[date]
        out.loc[date] = result
    return out
