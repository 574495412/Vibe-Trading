"""Bounded native source inputs and Registry snapshots for three existing alphas.

All actual scores come from Registry. No external factor/account simulator.
"""
import numpy as np
import pandas as pd
from backtest.loaders.cboe_vix import _calendar
from src.factors.registry import RegistryError

SUPPORTED = {
    'alpha101_023': {'high':20, 'close':1},
    'alpha101_024': {'close':200},
    'alpha101_060': {'high':1, 'low':1, 'close':10, 'volume':1},
}

# Explicit opt-in additions; the original default set and its behavior stay
# fixed so earlier frozen snapshot consumers do not acquire new factors.
ADDITIONAL_SUPPORTED = {
    'alpha101_013': {'close':5, 'volume':5},
    'alpha101_040': {'high':10, 'volume':10, 'close':1},
    'alpha101_053': {'high':10, 'low':10, 'close':10},
}

# Local explicit mathematical repair; never substitutes the legacy identifier.
CORRECTED_SUPPORTED = {'core_alpha013_exact_rank_cov': {'close':5, 'volume':5}}

# Conditional price rules are a separate explicit opt-in cohort. Nothing is
# added to the original default or earlier volume/range selections.
CONDITIONAL_SUPPORTED = {
    'alpha101_001': {'close':25},
    'alpha101_009': {'close':6},
    'alpha101_046': {'close':21},
}

# Further source interactions stay opt-in; spans include nested transforms,
# the prior close needed by returns, and declared current source fields.
INTERACTION_SUPPORTED = {
    'alpha101_007': {'close':67, 'volume':20},
    'alpha101_008': {'close':16, 'open':15},
    'alpha101_017': {'close':10, 'volume':24},
    'alpha101_021': {'close':8, 'volume':20},
    'alpha101_043': {'close':15, 'volume':39},
    'alpha101_101': {'open':1, 'high':1, 'low':1, 'close':1},
}


def alpha101_unit_boundaries(index,columns,events):
    """Use existing dated share/nonordinary boundaries without new collection."""
    _calendar(index)
    result=pd.DataFrame(False,index=index,columns=columns)
    for event in events:
        day=pd.Timestamp(event['date']);symbol=event['symbol']
        if (symbol not in columns or pd.isna(day)or day.tzinfo is not None
                or day!=day.normalize()or not event.get('source')):
            raise ValueError('Sourced dated unit events with exact stock identities required')
        if index[0]<=day<=index[-1]:result.iloc[index.searchsorted(day),columns.get_loc(symbol)]=True
    return result


def alpha101_snapshots(ohlc,volume,boundaries,*,decision_clocks,eligible,registry,identifiers=None):
    """Compute only declared completed snapshots through the native Registry.

    Each snapshot uses the full available price prefix but ONLY stocks with
    complete current source formation inputs and no unit boundary in its span.
    Thus an invalid stock cannot enter Alpha60's cross-sectional ranks and
    distort another stock before a post-computation output mask is applied.
    Past intermediate cross-sections are never published as historical scores.
    """
    definitions={**SUPPORTED,**ADDITIONAL_SUPPORTED,**CORRECTED_SUPPORTED,**CONDITIONAL_SUPPORTED,**INTERACTION_SUPPORTED}
    if identifiers is None:identifiers=list(SUPPORTED)
    if(not isinstance(identifiers,(list,tuple))or not identifiers
       or len(set(identifiers))!=len(identifiers)or any(name not in definitions for name in identifiers)):
        raise ValueError('Explicit nonempty unique supported factor identifiers required')
    if set(ohlc)!={'open','high','low','close'}:
        raise ValueError('Four original OHLC panels required')
    close=ohlc['close'];cal=_calendar(close.index)
    if close.empty or not close.columns.is_unique:raise ValueError('Nonempty unique stock axes required')
    if any(not f.index.equals(close.index)or not f.columns.equals(close.columns)for f in[*ohlc.values(),volume,boundaries]):
        raise ValueError('Exact OHLC/volume/unit axes required')
    if boundaries.isna().any().any()or not all(pd.api.types.is_bool_dtype(d)for d in boundaries.dtypes):
        raise ValueError('Known boolean unit-boundary mask required')
    if(not isinstance(decision_clocks,pd.Series)or not isinstance(decision_clocks.index,pd.DatetimeIndex)
       or decision_clocks.empty or not decision_clocks.index.is_unique or not decision_clocks.index.is_monotonic_increasing
       or not decision_clocks.index.isin(close.index).all()):raise ValueError('Ordered observed decision labels required')
    dates=decision_clocks.index
    if(not eligible.index.equals(dates)or not eligible.columns.equals(close.columns)or eligible.isna().any().any()
        or not all(pd.api.types.is_bool_dtype(d)for d in eligible.dtypes)):
        raise ValueError('Exact as-of boolean eligibility required')
    for day,value in decision_clocks.items():
        stamp=pd.Timestamp(value)
        if(pd.isna(stamp)or stamp.tzinfo is None or stamp<cal.session_close(day)
           or stamp.tz_convert('America/New_York').date()!=day.date()):
            raise ValueError('Current OHLC requires its completed aware exchange close')
    # Values after the last requested snapshot do not enter validation or math.
    daily={k:f.loc[:dates[-1]].astype(float)for k,f in ohlc.items()}
    valid=pd.DataFrame(True,index=daily['close'].index,columns=close.columns)
    for f in daily.values():valid &= np.isfinite(f)&f.gt(0)
    tolerance=daily['high']*1e-10
    valid &= daily['high'].ge(daily['low'])
    for k in['open','close']:valid &= daily[k].le(daily['high']+tolerance)&daily[k].ge(daily['low']-tolerance)
    daily={k:f.where(valid)for k,f in daily.items()}
    v=volume.loc[:dates[-1]].astype(float);daily['volume']=v.where(np.isfinite(v)&v.ge(0))
    support={};scores={};ledger=[];errors=[];calls=0
    for identifier in identifiers:
        requirements=definitions[identifier]
        admitted=pd.DataFrame(True,index=daily['close'].index,columns=close.columns)
        for field,span in requirements.items():
            admitted &= daily[field].notna().rolling(span,min_periods=span).sum().eq(span)
        span=max(requirements.values())
        admitted &= boundaries.loc[:dates[-1]].astype(int).rolling(span,min_periods=span).sum().eq(0)
        support[identifier]=admitted.reindex(dates)
        score=pd.DataFrame(np.nan,index=dates,columns=close.columns)
        for day in dates:
            cohort=close.columns[admitted.loc[day]]
            status='no_admitted_cohort'
            if len(cohort):
                prefix={k:f.loc[:day,cohort]for k,f in daily.items()}
                try:
                    value=registry.compute(identifier,prefix);calls+=1
                    score.loc[day,cohort]=value.loc[day];status='Registry_ok'
                except RegistryError as error:
                    calls+=1;status='Registry_rejected'
                    errors.append(dict(factor=identifier,decision=str(day.date()),error=str(error)))
            ledger.append(dict(factor=identifier,decision=str(day.date()),status=status,
                admitted_source_stocks=len(cohort),selected_stocks=int((score.loc[day].notna()&eligible.loc[day]).sum())))
        scores[identifier]=score.where(eligible)
    return dict(scores=scores,support=support,ledger=ledger,registry_calls=calls,registry_errors=errors,
        cross_section='Complete source/unit cohort at actual snapshot,then original eligibility mask',
        intermediate_past_cross_sections_reused=False)
