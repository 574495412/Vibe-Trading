"""Fully observed OpenSourceAP boundary arithmetic on native parent-income snapshots."""
import numpy as np
import pandas as pd

__alpha_meta__={
 'id':'core_parent_continuing_income_streak','nickname':'母公司持续经营利润增长连续性',
 'theme':['growth','quality'],
 'formula_latex':r'g_j=I_{t-3j}-I_{t-12-3j};\ n=1..8\ iff\ (g_0,..,g_{n-1})>0,g_n\le0;else0',
 'columns_required':['fund:parent_continuing_income','fund:parent_continuing_income_lag3m',
  'fund:parent_continuing_income_lag6m','fund:parent_continuing_income_lag9m',
  'fund:parent_continuing_income_lag12m','fund:parent_continuing_income_lag15m',
  'fund:parent_continuing_income_lag18m','fund:parent_continuing_income_lag21m',
  'fund:parent_continuing_income_lag24m','fund:parent_continuing_income_lag27m',
  'fund:parent_continuing_income_lag30m','fund:parent_continuing_income_lag33m',
  'fund:parent_continuing_income_lag36m'],
 'universe':['equity_us'],'frequency':['1M'],
 'decay_horizon':21,'min_warmup_bars':0,'stage':'research',
 'notes':'Pinned OpenSourceAP NumEarnIncrease boundary arithmetic;positive source direction. '
 'Input is single literal USD parent continuing-income quarter at exact monthly asof lags0,3,..36. '
 'All13 inputs required;unknownSECmeasurements not source missing-as-positive evidence. '
 'Allnine seasonal increases positive retains source default0,not intuitive capped8. '
 'Not CompustatIBQ,EPS,NCI-inclusive income,ordinary consecutive-quarter count or originalpaper replication. '
 'Prediction label/holding interval separate;no returns or validity certification.'
}
FIELDS=__alpha_meta__['columns_required']


def compute(panel):
    values=[panel[name].astype(float)for name in FIELDS]
    first=values[0]
    if any(not x.index.equals(first.index)or not x.columns.equals(first.columns)for x in values[1:]):
        raise ValueError('Parent-income calendar-lag inputs require identical axes')
    complete=np.logical_and.reduce([np.isfinite(x.to_numpy())for x in values])
    growth=[values[j]-values[j+4]for j in range(9)]
    output=pd.DataFrame(0.,index=first.index,columns=first.columns)
    positive=pd.DataFrame(True,index=first.index,columns=first.columns)
    for length in range(1,9):
        positive &= growth[length-1].gt(0)
        output=output.mask(positive&growth[length].le(0),float(length))
    return output.where(complete)
