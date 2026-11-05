"""Form all registered targets before any new economic evaluation."""
from datetime import datetime,timezone
from decimal import Decimal as D, ROUND_FLOOR
from pathlib import Path
import json
import numpy as np
import pandas as pd
import exchange_calendars as xcals

from . import factors
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/'factor_quality_upgrade_20261105_v1'
ETF=Path('/Users/chrise/GitHub/TradingAgents/data/research/equities_hkus_20261024_v006')


def load_inputs():
    policy=h.read(h.HERE/'policy.json')
    _,_,prices,_,contract=h.load_inputs(policy)
    manifest=h.read(h.DATA/'prices/manifest.json')
    cal=xcals.get_calendar('XNYS',start='2020-12-01',end='2026-10-01').schedule.loc['2021-01-04':h.LAST]
    close=pd.DataFrame(index=cal.index); quality={}
    for member in policy['members']:
        s=member['symbol']; entry=manifest['symbols'][s+'.US']
        path=h.DATA/'prices'/entry['signal_file']
        if h.sha(path)!=entry['signal_sha256']:raise ValueError('Signal input changed: '+s)
        f=pd.read_csv(path,index_col='date',parse_dates=['date'])
        observed=f.loc[f.index>=pd.Timestamp('2021-01-04')]
        if not observed.index.is_unique or observed[['close','dividend','split']].isna().any().any():
            raise ValueError('Missing or duplicate observed history')
        if (observed.dividend!=0).any():raise ValueError('Unmodeled warmup dividend')
        # Historical vendor split adjustment is already in the supplied units.
        # Only dates before the account anchor come from warmup; all later bars
        # use exactly the previously frozen execution source, including EXAS.
        overlaps=[]
        for day,row in prices[s].items():
            if pd.Timestamp(day) in f.index:
                overlaps.append(abs(float(f.loc[day,'close'])-float(row['close'])))
        past=f.loc[f.index<pd.Timestamp(h.FIRST),'close']
        account=pd.Series({pd.Timestamp(day):float(row['close']) for day,row in prices[s].items()})
        joined=pd.concat([past,account]); joined=joined.reindex(cal.index)
        if joined.loc[h.FIRST:('2026-03-20' if s=='EXAS' else h.LAST)].isna().any():
            raise ValueError('Missing active price window: '+s)
        close[s]=joined
        quality[s]={'warmup_file':str(path),'warmup_sha256':h.sha(path),
                    'first_observation':str(joined.first_valid_index().date()),
                    'overlap_close_max_difference':max(overlaps,default=0),
                    'account_source_wins_from':h.FIRST,'missing_leading_or_retired_rows':int(joined.isna().sum())}
    manifest_etf=h.read(ETF/'manifest.json'); p=ETF/'SPY.US.csv'
    if h.sha(p)!=manifest_etf['symbols']['SPY.US']['sha256']:raise ValueError('SPY input changed')
    spy=pd.read_csv(p,index_col='date',parse_dates=['date']).reindex(cal.index)
    if spy.isna().any().any() or not (spy['split']==0).all():raise ValueError('Incomplete SPY or unsupported split')
    tri=((spy.close+spy.dividend)/spy.close.shift()).iloc[1:].cumprod()
    tri=pd.concat([pd.Series([1.],index=spy.index[:1]),tri])*spy.close.iloc[0]
    close.index=close.index.tz_localize('UTC');tri.index=close.index
    prices['SPY']={str(d.date()):{key:str(row[key]) for key in ['open','high','low','close','volume']}
                   for d,row in spy.loc[h.FIRST:h.LAST].iterrows()}
    actions={str(d.date()):[{'date':str(d.date()),'kind':'dividends','amount':str(row.dividend)}]
             for d,row in spy.loc[h.FIRST:h.LAST].iterrows() if row.dividend}
    return policy,prices,contract,close,tri,actions,quality


def form():
    protocol=h.read(HERE/'protocol.json')
    for path,expected in protocol['sources'].items():
        if h.sha(path)!=expected:raise ValueError('Frozen input changed: '+path)
    output=HERE/'formation';output.mkdir(exist_ok=False)
    policy,prices,contract,close,tri,actions,quality=load_inputs()
    computed=factors.price_factors(close,tri)
    old=h.read(PRIOR/'results/decisions.json'); symbols=[m['symbol'] for m in policy['members']]
    decisions={}; diagnostic=[]
    for day,prior in old.items():
        stamp=pd.Timestamp(day,tz='UTC');states=prior['new']['states']
        eligible=[s for s in symbols if states[s]['eligible_for_reference_weights']]
        values={}; reasons={}
        for s in symbols:
            f=states[s]['fundamental']; row={k:float(frame.loc[stamp,s]) for k,frame in computed.items()}
            if f['status']=='AVAILABLE':
                v=f['facts_usd']; q=min(D(v['cfo']),D(v['income']))/D(v['assets'])
                if abs(q-D(f['score']))>D('1e-25'):raise ValueError('Q source arithmetic mismatch')
                row['Q']=float(q)
            else:row['Q']=float('nan')
            missing=[k for k,v in row.items() if not np.isfinite(v)]
            reasons[s]=missing+([] if s in eligible else ['not_tradeable'])
            if not reasons[s]:values[s]=row
        ranks={k:factors.percentile({s:v[k] for s,v in values.items()}) for k in ['Q','M','R','D','T']}
        allocations={}
        for name,components in protocol['candidates'].items():
            if name=='quality_momentum_sleeves':continue
            blended={s:sum(ranks[k][s] for k in components)/len(components) for s in values}
            allocations[name]=factors.targets(symbols,eligible,blended)
        allocations['quality_only']=factors.targets(symbols,eligible,ranks['Q'])
        allocations['momentum_only']=factors.targets(symbols,eligible,ranks['M'])
        combined={s:str((D(allocations['quality_only']['weights'][s])+D(allocations['momentum_only']['weights'][s]))/2) for s in symbols}
        allocations['quality_momentum_sleeves']={'weights':combined,
            'selected':sorted(set(allocations['quality_only']['selected'])|set(allocations['momentum_only']['selected'])),
            'ranking':None}
        gross=sum(map(D,combined.values()));each=(gross/len(eligible)).quantize(D('1e-18'),rounding=ROUND_FLOOR)
        allocations['universe_equal_weight']={'weights':{s:str(each if s in eligible else D(0)) for s in symbols}}
        for a in allocations.values():a['weights']['SPY']='0'
        allocations['spy_matched_gross']={'weights':{**dict.fromkeys(symbols,'0'),'SPY':str(gross)}}
        allocations['spy_buy_hold_full']={'weights':{**dict.fromkeys(symbols,'0'),'SPY':'1'}}
        for name,a in allocations.items():
            if name=='spy_buy_hold_full':continue
            residual=gross-sum(map(D,a['weights'].values()))
            if not D(0)<=residual<D('1e-17'):raise ValueError('Candidate gross mismatch')
        # Q-only must exactly reproduce the previous corrected-quality allocation
        # unless an explicitly recorded new price input becomes unavailable.
        prior_weights=prior['new']['allocation']['reference_weights']
        q_parity=all(D(allocations['quality_only']['weights'][s])==D(prior_weights[s]) for s in symbols)
        decisions[day]={'asof':prior['original']['asof'],'eligible':eligible,'common_known':sorted(values),
            'unknown_reasons':reasons,'raw_factors':values,
            'percentile_ranks':{k:{s:str(v) for s,v in scores.items()} for k,scores in ranks.items()},
            'allocations':allocations,'target_gross':str(gross),'Q_prior_target_exact_parity':q_parity}
        for s,vals in values.items():diagnostic.append({'date':day,'symbol':s,**vals})
    immutable_json(output/'decisions.json',decisions)
    immutable_json(output/'data_quality.json',{'prices':quality,'known_company_decisions':len(diagnostic),
        'total_company_decisions':len(decisions)*10,'Q_prior_target_parity_all':all(d['Q_prior_target_exact_parity'] for d in decisions.values()),
        'exhaustive_action_certification':False,'sources_current_vintage':True,'manual_TSLA_exception_backdated':False})
    frame=pd.DataFrame(diagnostic)
    immutable_json(output/'factor_diagnostics.json',{'pooled_spearman':frame[['Q','M','R','D','T']].corr(method='spearman').to_dict(),
        'meaning':'Descriptive same-time rank dependence, not evidence of predictive power or independent factors.'})
    immutable_json(output/'seal.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'protocol_sha256':h.sha(HERE/'protocol.json'),'sources':protocol['sources'],
        'code':{str(p):h.sha(p) for p in [Path(__file__),HERE/'factors.py',
            Path(factors.market_residual_momentum.__file__)]},
        'decisions_sha256':h.sha(output/'decisions.json'),'historical_decisions_are_simulated':True,
        'independent_oos_verified':False,'orders_enabled':False})
    print(json.dumps({'decisions':len(decisions),'known_rows':len(diagnostic),
        'quality_prior_targets_equal':all(d['Q_prior_target_exact_parity'] for d in decisions.values())}),flush=True)


if __name__=='__main__':form()
