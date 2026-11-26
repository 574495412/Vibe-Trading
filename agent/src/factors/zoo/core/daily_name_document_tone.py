"""A whole-document nameset-tone proxy,explicitly not issuer sentiment."""
import numpy as np
__alpha_meta__={
'id':'core_daily_name_document_tone','nickname':'Frozen-name daily document-tone proxy','theme':['sentiment'],
'formula_latex':r'\sum_{j=1}^{N}Tone_j/(100N),\quad0\text{ if }N=0','columns_required':['close'],'extras_required':['daily_nameset_count','daily_nameset_tone_sum'],
'universe':['equity_us'],'frequency':['1M'],'min_warmup_bars':0,'decay_horizon':21,'stage':'research',
'notes':'Local control/persistence hypothesis:equal-source-row mean GKG1.0document tone for single exact2022legal-name rows. No economic news surprise or validated issuer-specific sentiment claim. Multiple eligible issuer rows excluded;no qualifying row gives declared neutral0;missing source/ambiguous alias stays unknown. Does not use current LLM labels,pretrained weights or financial outcome fitting.'}
def compute(panel):
    count=panel['daily_nameset_count'];total=panel['daily_nameset_tone_sum']
    valid=np.isfinite(count)&count.ge(0)&count.eq(count.round())&np.isfinite(total)&total.abs().le(100*count)
    result=total.div(100*count.where(count.gt(0))).where(valid)
    return result.mask(valid&count.eq(0),0.)
