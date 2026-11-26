"""Complete-input price-only research adaptation of pinned OpenSourceAP ChTax."""
import numpy as np
__alpha_meta__={
    'id':'core_quarterly_tax_change_assets','theme':['quality'],
    'formula_latex':r'(TXTQ_t-TXTQ_{t-12m})/AT_{t-12m}',
    'columns_required':['fund:quarter_tax_current','fund:quarter_tax_lag12m','fund:annual_assets_lag12m'],
    'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':63,'stage':'research',
    'notes':'Positive pinned ChTax direction. Literal direct75..105day SEC IncomeTaxExpenseBenefit,exact12calendar-month asof snapshots and annual USD point Assets. All signs including tax benefits/zero retained;assets must be positive. Native330..400day fiscal-end spacing guard and acceptance/age conventions are local adaptations,not certified CompustatTXTQ/AT or original-paper replication. Source3calendar-month prediction differs from original monthly funded holding policy;63is descriptive,not fixed-session label length. Overlapping predictive labels are not account profits.'
}
def compute(panel):
    a,b,c=[panel[key]for key in ['fund:quarter_tax_current','fund:quarter_tax_lag12m','fund:annual_assets_lag12m']]
    valid=np.isfinite(a)&np.isfinite(b)&np.isfinite(c)&c.gt(0)
    with np.errstate(over='ignore',divide='ignore',invalid='ignore'):value=(a-b)/c
    return value.where(valid&np.isfinite(value))
