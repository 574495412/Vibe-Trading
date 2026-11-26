"""Local source-characteristic adaptation,not turnover-paper replication."""
from src.quantlib.volume_momentum import high_share_volume_momentum as compute
__alpha_meta__={
'id':'core_high_share_volume_momentum','nickname':'High share-volume momentum decile','theme':['momentum','volume'],
'formula_latex':r'Decile(P_{t-1}/P_{t-6}-1)\;\text{if}\;Tercile(MeanVol_{t-5:t})=3',
'columns_required':['close'],'extras_required':['lagged_month_close','lagged_six_month_close','mean_monthly_share_volume','complete_observed_months','selection_eligible'],
'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
'notes':'Independent native mathematical implementation of a pinned OpenSourceAP MomVol characteristic:five lagged monthly returns,6calendar-month raw share-volume mean min5,deciles and topvolume tercile,warmup after bins. Local strict complete-month24history,universe and no-return-zero-fill differ. Raw shares are not paper turnover;Top10/dropout1monthly cash account is not paper long-short3month cohorts. No GPL reference source or utility imported/vendored. Conditional source-volume units are not tape/capacity certification.'}
