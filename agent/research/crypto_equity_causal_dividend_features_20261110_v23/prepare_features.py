"""Prepare features through the native dividend owner and Registry, never account returns."""
from copy import deepcopy
import json
import os
import sys
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha

p=read(HERE/'feature_protocol.json')
for f,d in {**p['protected_hashes'],**p['input_hashes'],**p['owner_hashes']}.items(): assert sha(f)==d,f
out=HERE/'runtime/features_v1'; out.mkdir(parents=True,exist_ok=False)
os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),MPLCONFIGDIR=str(out/'matplotlib'))
sys.path.insert(0,str(ROOT/'agent'))
from src.config.accessor import reset_env_config
reset_env_config()
from src.factors.registry import Registry
from src.factors.base import zscore
from backtest.dividend_features import causal_cash_reinvestment_index, history_window_mask, dividend_holding_labels
import exchange_calendars as xcals

frames={s['symbol']:pd.read_csv(s['path'],index_col=0,parse_dates=True) for s in p['sources']}
events=[r['technical_config'] for r in read(p['dividend_configs_path'])]; fx=read(p['fx_path'])
assert len(events)==176 and all(e['withholding_rate']==0 for e in events)
index=next(iter(frames.values())).index
expected=xcals.get_calendar('XHKG',start='2017-01-01',end='2027-02-01').sessions.difference(pd.to_datetime(['2023-07-17','2023-09-01','2023-09-08']))
assert index.equals(expected[(expected>=index[0])&(expected<=index[-1])])
raws={}; results={}; checks=[]; members=[]; journal_rows=0
for symbol,f in frames.items():
    raw=f[['open','high','low','close','volume']]
    assert raw.index.equals(index) and np.isfinite(raw).all().all() and raw.volume.gt(0).all()
    if f.core_member.eq(1).any(): members.append(symbol)
    e=[e for e in events if e['symbol']==symbol]; other=[e for e in p['other_actions'] if e['symbol']==symbol]
    if other:
        try: causal_cash_reinvestment_index(raw,symbol=symbol,events=e,fx_observations=fx,non_dividend_events=other,max_fx_age_days=14)
        except ValueError as exc:
            assert str(exc).startswith('UNSUPPORTED_DIVIDEND_FEATURE_ACTION:'),str(exc)
            save(out/(symbol+'_strict_expected_failure.json'),{'error':str(exc),'expected':True,'not_a_supported_account_action':True})
        else: raise AssertionError('unsupported action did not raise')
    kwargs=dict(symbol=symbol,events=e,fx_observations=fx,non_dividend_events=other,max_fx_age_days=14,unsupported_policy='segment')
    result=causal_cash_reinvestment_index(raw,**kwargs)
    result.journal.to_json(out/(symbol+'_feature_journal.json'),orient='index',indent=2,double_precision=15)
    save(out/(symbol+'_censoring.json'),result.censoring)
    # Prefix invariance is checked at actual sessions, not assumed from formulas.
    for cut in ['2020-12-31','2024-06-28','2025-04-28']:
        prefix=causal_cash_reinvestment_index(raw.loc[:cut],**kwargs)
        pd.testing.assert_series_equal(prefix.values,result.values.loc[:cut],check_exact=True)
        pd.testing.assert_frame_equal(prefix.journal,result.journal.loc[:cut],check_exact=True)
    cut='2024-01-02'
    changed=deepcopy(e)
    for a in changed:
        if a.get('conversion_known_date','0000')>=cut: a['final_hkd_amount']*=1.07
    later=deepcopy(fx)
    for q in later:
        if q['known_date']>=cut: q['hkd_per_unit']*=1.01
    for name,override in [('future_final_amount',{'events':changed}),('future_fx',{'fx_observations':later})]:
        perturbed=causal_cash_reinvestment_index(raw,**{**kwargs,**override})
        pd.testing.assert_series_equal(result.values.loc[:cut],perturbed.values.loc[:cut],check_exact=True)
        pd.testing.assert_frame_equal(result.journal.loc[:cut],perturbed.journal.loc[:cut],check_exact=True)
    changed_prices=raw.copy(); changed_prices.loc[changed_prices.index>pd.Timestamp(cut),['open','high','low','close']]*=1.03
    perturbed=causal_cash_reinvestment_index(changed_prices,**kwargs)
    pd.testing.assert_series_equal(result.values.loc[:cut],perturbed.values.loc[:cut],check_exact=True)
    results[symbol]=result; raws[symbol]=raw; journal_rows+=len(result.journal)
    checks.append({'symbol':symbol,'rows':len(raw),'dividends':len(e),'unresolved_actions':len(other),'feature_boundary_rows':len(result.censoring),
        'truncation_cuts_passed':3,'future_perturbations_passed':3,'cash_reinvestment_sessions':int(result.journal.cash_reinvested.gt(0).sum()),
        'cash_reinvestment_is_fractional_feature_only':True})
    print('FEATURE',symbol,len(e),'dividends',len(other),'censored actions',flush=True)
close=pd.DataFrame({s:r.values for s,r in results.items()})
segments=pd.DataFrame({s:r.segments for s,r in results.items()})
# Synthetic HLC preserves same-session nominal H/C and L/C ratios; factor observations only.
panel={'close':close,'high':pd.DataFrame({s:raws[s].high/raws[s].close*close[s] for s in close}),
       'low':pd.DataFrame({s:raws[s].low/raws[s].close*close[s] for s in close})}
reg=Registry(); scores={}; masks={}
for name,definition in p['factors'].items():
    value=reg.compute(definition['id'],panel)
    mask=pd.DataFrame({s:history_window_mask(results[s],definition['lookback']) for s in close})
    value=value.where(mask)
    if definition.get('restandardize_after_history_mask'): value=zscore(value)
    # Registry computation itself must also be causal through cross-sectional normalization.
    cut=int(index.searchsorted(pd.Timestamp('2024-07-01')))
    prefix=reg.compute(definition['id'],{k:v.iloc[:cut] for k,v in panel.items()}).where(mask.iloc[:cut])
    if definition.get('restandardize_after_history_mask'): prefix=zscore(prefix)
    pd.testing.assert_frame_equal(prefix,value.iloc[:cut],check_exact=True)
    value.to_csv(out/(name+'.csv')); mask.to_csv(out/(name+'_history_mask.csv'))
    scores[name]=value; masks[name]=mask
close.to_csv(out/'cash_reinvestment_feature.csv'); segments.to_csv(out/'segments.csv')
for h in p['label_horizons']:
    label={}; censor=[]
    for s in close:
        r=dividend_holding_labels(raws[s],symbol=s,events=[e for e in events if e['symbol']==s],fx_observations=fx,horizon=h,
            non_dividend_events=[e for e in p['other_actions'] if e['symbol']==s],max_fx_age_days=14)
        label[s]=r.values; censor+=r.censoring
    pd.DataFrame(label).to_csv(out/f'holding_labels_{h}.csv'); save(out/f'label_censoring_{h}.json',censor)
# All strategy execution quotes are copied from the nominal input; old hindsight TRI is excluded.
paths={}
for s,raw in raws.items():
    f=raw.copy()
    for c in ['active','core_member']: f[c]=frames[s][c]
    f['causal_cash_reinvestment_feature']=close[s]
    for name,value in scores.items(): f[name]=value[s]
    target=out/'native_inputs'/(s+'.csv'); target.parent.mkdir(parents=True,exist_ok=True)
    f.to_csv(target,index_label='date'); paths[s]=str(target)
    pd.testing.assert_frame_equal(pd.read_csv(target,index_col=0,parse_dates=True)[list(raw.columns)],raw)
prepared={'owner_version':p['owner_version'],'feature_protocol_sha256':sha(HERE/'feature_protocol.json'),'members':members,'symbols':list(close),'sessions':len(index),
    'first':str(index[0].date()),'last':str(index[-1].date()),'features_path':str(out),'native_paths':paths,
    'source_contracts':len(events),'unresolved_actions':len(p['other_actions']),'history_censoring_is_not_account_action_resolution':True,
    'exact_execution_quote_parity':True,'feature_validation':checks,'journal_rows':journal_rows,
    'input_hashes':{str(f):sha(f) for f in out.rglob('*') if f.is_file() and f.suffix in {'.csv','.json'}},
    'strategy_return_evidence':'NOT_YET_RUN','independent_validation':False}
save(HERE/'features_prepared.json',prepared)
print('PREPARED',len(close),'sessions',len(close.columns),'symbols; new strategy outcomes0',flush=True)
