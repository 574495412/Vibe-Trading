"""Known monthly60-close windows for native PCA price-deviation research."""
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar
from src.quantlib.neutralization import price_pca_residuals


def pca_residual_window(price,blocked,eligible,nominal_close,*,as_of):
    """Fixed495 pool adapts QC's current liquid20;all other formula terms fixed.

    Exactly60 known closes ending at completed decision,strict no-cross-event
    input,original baseline eligibility and observed nominal close>$5. No
    missing-price fill,current universe substitution or future data fitting.
    """
    _calendar(price.index)
    if (not price.index.equals(blocked.index) or not price.columns.equals(blocked.columns)
            or blocked.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(x) for x in blocked.dtypes)):
        raise ValueError('Aligned prices and explicit boolean event boundaries required')
    if not eligible.index.equals(price.columns) or not nominal_close.index.equals(price.columns):
        raise ValueError('Exactly aligned decision eligibility and nominal quotes required')
    if not eligible.isin([True,False]).all():raise ValueError('Known decision eligibility required')
    day=pd.Timestamp(as_of)
    if day not in price.index:raise ValueError('Observed completed decision required')
    window=price.loc[:day].tail(60)
    if len(window)!=60:raise ValueError('Complete60session window required')
    valid=(np.isfinite(window).all()&window.gt(0).all()&~blocked.loc[window.index].iloc[1:].any()
           &eligible&np.isfinite(nominal_close)&nominal_close.gt(5.))
    selected=window.loc[:,valid]
    if len(selected.columns)<5:raise ValueError('Insufficient admitted stocks for three-PC residual')
    return selected,price_pca_residuals(selected,n_components=3)
