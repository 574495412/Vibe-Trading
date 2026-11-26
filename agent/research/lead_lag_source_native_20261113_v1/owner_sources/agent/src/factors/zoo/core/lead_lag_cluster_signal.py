"""Source-bound signed clustered cross-stock forecast;research only."""
import numpy as np

__alpha_meta__={
    'id':'core_lead_lag_cluster_signal','theme':['momentum'],
    'formula_latex':r'S_t(m)=\mathrm{sign}(\sum_i B_{i,C_m}\theta_{i,C_m}\operatorname{EWM}_4(\bar r_i)_{t})',
    'columns_required':['close'],'extras_required':['lead_lag_cluster_signal'],
    'universe':['equity_us'],'frequency':['1d'],'min_warmup_bars':0,
    'decay_horizon':1,'stage':'research',
    'notes':'Local source-bound implementation of Bennett etal2022,MIT15b3fb6. '
            'Native lead_lag_clusters owns252return graph,distanceCCF1-5,RWsimilarity '
            'eigensolve,10clusters,250rowOLS and leading-input forecasts. Exact signed '
            'values[-1,0,1];not news sentiment or actual supplier/analyst links. '
            'Source predictor-column/eigensolver fixes,currentlibrary/seed and '
            'fixed2022stock/price-only/strictmissing/twomonth adaptations explicit. '
            'No source leverage/voltarget or published funded performance claim. '
            'One-day forecast does not imply a profitable monthly holding strategy.'
}


def compute(panel):
    value=panel['lead_lag_cluster_signal'].astype(float)
    return value.where(np.isfinite(value)&value.isin([-1.,0.,1.]))
