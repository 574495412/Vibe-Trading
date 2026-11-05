"""Reuse audited factor modules and form targets independently of replay returns."""
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_FLOOR
from pathlib import Path
import json
import numpy as np
import pandas as pd
from src.factors.zoo.core import cfo_improvement_assets
from src.factors.zoo.fundamental import asset_growth
from ..factor_quality_upgrade_20261105_v1 import conservative_profitability
from ..factor_combinations_20261105_v1.factors import percentile, targets
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json
from .coverage import HERE, PRIOR


def load_inputs():
    policy = h.read(h.HERE / 'policy.json')
    _, _, prices, _, contract = h.load_inputs(policy)
    etf = h.read(HERE.parent / 'factor_etf_combinations_20261105_v1/data.json')
    for symbol in ('SPY', 'QQQ'):
        prices[symbol] = {day: row for day, row in etf['prices'][symbol].items() if h.FIRST <= day <= h.LAST}
    actions = {s: etf['dividends'][s] for s in ('SPY', 'QQQ')}
    return policy, prices, contract, actions


def panels(coverage):
    days = list(coverage['cells']); old = h.read(PRIOR)
    index = pd.DatetimeIndex([old[d]['original']['asof'] for d in days])
    symbols = sorted(coverage['cells'][days[0]])
    panel = {name: pd.DataFrame(np.nan, index=index, columns=symbols) for name in
        ('fund:cfo', 'fund:previous_cfo', 'fund:net_income', 'fund:total_assets', 'fund:asset_growth')}
    available = pd.DataFrame({s: pd.Series(pd.NaT, index=index, dtype='datetime64[ns, UTC]') for s in symbols})
    mapping = {'fund:cfo':'cfo','fund:previous_cfo':'previous_cfo','fund:net_income':'income','fund:total_assets':'assets'}
    for day, at in zip(days, index):
        for s, row in coverage['cells'][day].items():
            if not row['eligible'] or row['common_status'] != 'AVAILABLE':
                continue
            f = row['fields']
            for key, field in mapping.items():
                panel[key].loc[at,s] = float(f[field]['value'])
            panel['fund:asset_growth'].loc[at,s] = float((D(f['assets']['value'])-D(f['previous_assets']['value']))/D(f['previous_assets']['value']))
            available.loc[at,s] = pd.Timestamp(row['prior_quality_state']['filing_available_at_utc'])
    panel['available_at'] = available
    return days, symbols, panel


def form():
    protocol = h.read(HERE / 'protocol.json')
    for path, digest in protocol['sources'].items():
        if h.sha(path) != digest: raise ValueError('Frozen source changed: '+path)
    coverage = h.read(HERE / 'coverage.json'); days, symbols, panel = panels(coverage)
    computed = {'Q': conservative_profitability.compute(panel), 'I': asset_growth.compute(panel),
                'C': cfo_improvement_assets.compute(panel)}
    old = h.read(PRIOR); decisions = {}; diagnostics = []
    for day, at in zip(days, panel['fund:cfo'].index):
        rows = coverage['cells'][day]; eligible = [s for s in symbols if rows[s]['eligible']]
        values = {s: {k:float(f.loc[at,s]) for k,f in computed.items()} for s in symbols
                  if s in eligible and all(np.isfinite(f.loc[at,s]) for f in computed.values())}
        ranks = {k:percentile({s:v[k] for s,v in values.items()}) for k in computed}
        allocations = {}
        for name, components in protocol['candidates'].items():
            blend = {s:sum(ranks[k][s] for k in components)/len(components) for s in values}
            allocations[name] = targets(symbols, eligible, blend)
        for name, factor in [('quality_only','Q'),('investment_only','I'),('cashflow_improvement_only','C')]:
            allocations[name] = targets(symbols, eligible, ranks[factor])
        gross = sum(map(D, allocations['quality_only']['weights'].values()))
        each = (gross/len(eligible)).quantize(D('1e-18'), rounding=ROUND_FLOOR)
        allocations['universe_equal_weight'] = {'weights':{s:str(each if s in eligible else D(0)) for s in symbols}}
        for a in allocations.values(): a['weights'].update(SPY='0', QQQ='0')
        for name, symbol, weight in [('spy_matched_gross','SPY',gross),('spy_full_monthly','SPY',D(1)),('qqq_full_monthly','QQQ',D(1))]:
            w = dict.fromkeys(symbols+['SPY','QQQ'],'0'); w[symbol] = str(weight)
            allocations[name] = {'weights':w}
        prior_weights = old[day]['new']['allocation']['reference_weights']
        parity = all(D(allocations['quality_only']['weights'][s])==D(prior_weights[s]) for s in symbols)
        if not parity: raise ValueError('Common-input quality control changed from prior cohort')
        for name, a in allocations.items():
            expected = D(1) if name.endswith('_full_monthly') else gross
            if not D(0) <= expected-sum(map(D,a['weights'].values())) < D('1e-17'):
                raise ValueError('Gross mismatch')
        decisions[day] = {'asof':at.isoformat(),'eligible':eligible,'common_known':sorted(values),
            'library_scores':values,'percentile_ranks':{k:{s:str(v) for s,v in r.items()} for k,r in ranks.items()},
            'allocations':allocations,'target_gross':str(gross),'Q_prior_target_exact_parity':parity,
            'unknown_reasons':{s:rows[s].get('reason','not_tradeable') for s in symbols if s not in values}}
        for s, scores in values.items(): diagnostics.append({'date':day,'symbol':s,**scores})
    out = HERE / 'formation'; out.mkdir(exist_ok=False)
    immutable_json(out / 'decisions.json',decisions)
    immutable_json(out / 'diagnostics.json',{'common_rows':len(diagnostics),'decisions':len(decisions),
        'pooled_spearman':pd.DataFrame(diagnostics)[['Q','I','C']].corr(method='spearman').to_dict(),
        'meaning':'Contemporaneous dependence, not predictive evidence or independent OOS.'})
    paths = [Path(__file__), Path(cfo_improvement_assets.__file__), Path(asset_growth.__file__), Path(conservative_profitability.__file__)]
    immutable_json(out / 'seal.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'protocol_sha256':h.sha(HERE/'protocol.json'),'sources':protocol['sources'],
        'code':{str(p):h.sha(p) for p in paths},'decisions_sha256':h.sha(out/'decisions.json'),
        'independent_oos_verified':False,'orders_enabled':False})
    print(json.dumps({'decisions':len(decisions),'common_rows':len(diagnostics),'quality_prior_target_exact_parity':True}))


if __name__ == '__main__':
    form()
