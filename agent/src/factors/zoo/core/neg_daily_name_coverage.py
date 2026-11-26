"""Local low-visibility hypothesis on declared daily nameset-row counts."""
import numpy as np
__alpha_meta__={
'id':'core_neg_daily_name_coverage','nickname':'Negative frozen-name daily media coverage','theme':['sentiment'],
'formula_latex':r'-\log(1+N_{i,t})','columns_required':['close'],'extras_required':['daily_nameset_count'],
'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
'notes':'Local falsification inspired by Fang-Peress low-media premium,not replication of their monthly newspaper measure. N is one admitted daily GKG1.0file unique raw nameset rows with one unambiguous exact2022legal-name match. Missing archive/ambiguous alias is unknown;zero means zero qualifying rows under this fixed source-name contract,not no company news. Registry formula does not prove entity relevance,coverage completeness or historical first-seen.'}
def compute(panel):
    count=panel['daily_nameset_count'];valid=np.isfinite(count)&count.ge(0)&count.eq(count.round())
    return -np.log1p(count.where(valid))
