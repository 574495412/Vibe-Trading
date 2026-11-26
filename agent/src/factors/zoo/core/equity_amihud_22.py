"""Daily Amihud illiquidity characteristic, in a single stock-quote currency."""
import numpy as np
import pandas as pd

__alpha_meta__ = {
    "id": "core_equity_amihud_22",
    "nickname": "22 日 Amihud 非流动性",
    "theme": ["volume"],
    "formula_latex": r"10^6\operatorname{Mean}_{22}\left(\frac{|P^{TR}_t/P^{TR}_{t-1}-1|}{P^{nominal}_t V^{shares}_t}\right)",
    "columns_required": ["close", "volume"],
    "extras_required": ["nominal_close"],
    "universe": ["equity_us", "equity_hk"],
    "frequency": ["1d"],
    "decay_horizon": 21,
    "min_warmup_bars": 23,
    "stage": "research",
    "notes": (
        "Local implementation of Amihud (2002), with the 22-session smoothing "
        "described by NYU V-Lab https://vlab.stern.nyu.edu/docs/liquidity/ILLIQ-HIST. "
        "Not a copied V-Lab implementation. close must be an already action-aware "
        "return-compatible feature; nominal_close and volume must be contemporaneous "
        "unadjusted price and share units. Multiplication gives local-currency traded "
        "value; never mix quote currencies in one cross section. The 1e6 multiplier "
        "only changes display scale. Higher values mean less liquid, not better "
        "execution. A positive expected-return premium is a research hypothesis, "
        "not a capacity estimate. Missing, zero or invalid observations invalidate "
        "the complete 22-session window. No fill, winsorization or fitted direction."
    ),
}


def compute(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    frames = [panel[k] for k in ("close", "volume", "nominal_close")]
    if not all(isinstance(f, pd.DataFrame) for f in frames):
        raise TypeError("close, volume and nominal_close must be DataFrames")
    close, volume, nominal = frames
    if any(not f.index.equals(close.index) or not f.columns.equals(close.columns) for f in frames[1:]):
        raise ValueError("Inputs must have identical index and columns")
    if not close.index.is_unique or not close.index.is_monotonic_increasing or not close.columns.is_unique:
        raise ValueError("Require unique chronological observations and unique assets")
    close, volume, nominal = [f.astype(float).where(lambda x: np.isfinite(x) & x.gt(0)) for f in frames]
    traded_value = (nominal * volume).where(lambda x: np.isfinite(x) & x.gt(0))
    daily = close.pct_change(fill_method=None).abs().div(traded_value)
    return daily.rolling(22, min_periods=22).mean().mul(1e6).replace([np.inf, -np.inf], np.nan)
