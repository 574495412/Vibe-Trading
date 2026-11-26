"""Negative completed-window PCA price-residual zscore;research only."""
import numpy as np
__alpha_meta__={
    'id':'core_pca_price_residual_reversal','nickname':'PCA价格残差反转',
    'theme':['reversal'],'formula_latex':r'-\frac{e_{t,i}-\overline e_i}{s(e_i)},\quad e=X-[1,XV_3]B',
    'columns_required':['close'],'extras_required':['pca_price_residual_zscore'],
    'universe':['equity_us'],'frequency':['1d'],'min_warmup_bars':0,
    'decay_horizon':21,'stage':'research',
    'notes':'Native pca_residual_inputs owns60complete known closes,3PC centeredloglevels,OLSconstant andsampleSD. '
            'Negative source residual supports meanreversion. Fixed2022US495/baselineeligible universe '
            'replaces QCcurrentliquid20;priceonly/nominal>$5/monthend adaptation explicit. '
            'Continuous factor,not threshold-1.5 source weights,AvellanedaLeeOU or published portfolio reproduction. '
            'Zero warmup denotes admitted external model field,not fewer than60rawcloses.'
}
def compute(panel):
    value=panel['pca_price_residual_zscore'].astype(float)
    return -value.where(np.isfinite(value))
