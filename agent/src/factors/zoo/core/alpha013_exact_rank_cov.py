"""Explicit numerical correction of Alpha013, not a new economic mechanism."""
import numpy as np
import pandas as pd

__alpha_meta__={
    'id':'core_alpha013_exact_rank_cov','nickname':'Alpha013精确排名协方差（显式修正版）',
    'theme':['volume'],'formula_latex':r'-rank(cov(rank(close),rank(volume),5))',
    'columns_required':['close','volume'],'universe':['equity_us'],'frequency':['1D'],
    'decay_horizon':5,'min_warmup_bars':5,'stage':'research',
    'notes':'Paper1601.00991v3 Alpha013;local explicit numericrepair,notnewalpha mechanism. '
            'Twice-average integer ranks preserve ties;within fixed complete5row sourcecohort, '
            '5sum(xy)-sum(x)sum(y) is an exactly representable integer covariance numerator, '
            'whose positive common denominator cancels in outercrosssectional rank. '
            'Changing/unknown cohort counts in a5rowwindow remainUNKNOWN. '
            'Restricted to<=100000columns tokeep all rolling integer arithmetic below2^53. '
            'Legacyalpha101_013/defaultsource consumers unchanged;no source/cost/window/sign tuning.'
}


def compute(panel):
    close=panel['close'].astype(float);volume=panel['volume'].astype(float)
    if not close.index.equals(volume.index)or not close.columns.equals(volume.columns)or close.shape[1]>100000:
        raise ValueError('Aligned bounded close/volume cohort required')
    close=close.where(np.isfinite(close));volume=volume.where(np.isfinite(volume))
    cx=close.notna().sum(axis=1);cy=volume.notna().sum(axis=1)
    constant=(cx.eq(cy).rolling(5,min_periods=5).sum().eq(5)
        &cx.rolling(5,min_periods=5).min().eq(cx.rolling(5,min_periods=5).max())
        &cy.rolling(5,min_periods=5).min().eq(cy.rolling(5,min_periods=5).max()))
    x=close.rank(axis=1,method='average')*2
    y=volume.rank(axis=1,method='average')*2
    valid=(x.notna()&y.notna()).rolling(5,min_periods=5).sum().eq(5)
    # Half-ranks times2 and their bounded crossproducts are integers. Rolling
    # sums remain exact in float64 at this declared maximum cohort size.
    numerator=5*(x*y).rolling(5,min_periods=5).sum()-x.rolling(5,min_periods=5).sum()*y.rolling(5,min_periods=5).sum()
    numerator=numerator.where(valid).where(constant,axis=0)
    return -numerator.rank(axis=1,method='average',pct=True,na_option='keep')
