"""Matched non-volume control on the same lagged monthly-return bins."""
from src.quantlib.volume_momentum import lagged_momentum_decile as compute
__alpha_meta__={
'id':'core_lagged_monthly_momentum_decile','nickname':'Five lagged months momentum decile','theme':['momentum'],
'formula_latex':r'Decile(P_{t-1}/P_{t-6}-1)',
'columns_required':['close'],'extras_required':['lagged_month_close','lagged_six_month_close','complete_observed_months','selection_eligible'],
'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
'notes':'Local matched characteristic control for high-share-volume MomVol adaptation;five monthly returns,skip current month,24complete observed monthly rows,warmup after bins. Full calendar endpoint admission is native-loader-owned. This control removes volume gating;it does not claim original paper portfolio replication or continuous-momentum tie-breaking.'}
