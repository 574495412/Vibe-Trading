"""Research-only source36month/24observation monthly share-volume SD."""
from src.quantlib.volume_variability import negative_monthly_volume_sd as compute

__alpha_meta__={
    'id':'core_neg_monthly_volume_sd36','theme':['volume','liquidity'],
    'formula_latex':r'-\operatorname{SD}_{ddof=1}(V_{t-35},\ldots,V_t),\ n\ge24',
    'columns_required':['volume'],'nullable_columns':['volume'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,
    'decay_horizon':21,'stage':'research',
    'notes':'Pinned OpenSourceAP VolSD36monthly sampleSD/min24 plus metadata negative sign. '
      'Complete calendar monthly nominal share sums;unknown months skipped within36,not zero-filled '
      'or compressed. A missing current volume can still yield a valid historical estimate. '
      'Not dollar volume,variance,coefficient of variation or turnover. FixedUS495cohort differs '
      'from metadata NYSEfilter and CRSP source. Source GPLcode read only,not imported. '
      'Nominal reconstructed units and prior source limitations retained;not accepted alpha.'
}
