"""Independent native weight allocation from pre-admitted source characteristics.
Consumes actual detached native state;never simulates trades,cash or account NAV.
"""
import math


def weekly_clenow_weights(ranking,features,state,*,entry_allowed,top_fraction=.2,risk_per_stock=.001):
    if not isinstance(entry_allowed,bool) or not math.isfinite(top_fraction) or not 0<top_fraction<=1 or not math.isfinite(risk_per_stock) or risk_per_stock<=0:raise ValueError('Known gate and valid fixed allocation rules required')
    nav=float(state['equity'])
    if not math.isfinite(nav) or nav<=0:raise ValueError('Positive actual open equity required')
    ordered=sorted((s for s,value in ranking.items() if math.isfinite(value)),key=lambda s:(-ranking[s],s))
    # Match source Math.Round default(to-even) for20% of the admitted universe.
    limit=int(round(top_fraction*len(ranking)));result={};remaining=1.
    for symbol in ordered[:limit]:
        row=features[symbol]
        if not row['above_ma100'] or not math.isfinite(row['max_abs_move90']) or row['max_abs_move90']>=.15:continue
        price=float(row['feature_close']);atr=float(row['atr20'])
        if not math.isfinite(price) or price<=0 or not math.isfinite(atr) or atr<=0:continue
        raw=min(remaining,risk_per_stock*price/atr)
        if entry_allowed:weight=raw
        else:
            position=state['positions'].get(symbol);opening=state['opens'].get(symbol)
            if position is None or opening is None or not math.isfinite(opening) or opening<=0:weight=0.
            else:weight=min(raw,float(position['size'])*opening/nav)
        if weight>0:result[symbol]=weight;remaining=max(0.,remaining-weight)
    if sum(result.values())>1+1e-12:raise ValueError('Unlevered source allocation exceeded cash budget')
    return result
