"""Native funded-state targets for fixed source entry/exit rules; no simulator."""
import math


def connors_weights(features, state, *, policy, execution):
    if policy not in {'cumulative_rsi', 'rsi30_control', 'vix_rsi'}:
        raise ValueError('Frozen source policy required')
    nav = float(state['equity']); cash = float(state['available_cash'])
    if not math.isfinite(nav) or nav <= 0 or not math.isfinite(cash):
        raise ValueError('Known positive native equity and available cash required')
    positions = state['positions']; locked = state.get('modeled_pending_child_sales', {})
    weights = {}; survivors = set()
    for symbol, position in positions.items():
        qty = float(position['size']); opening = float(state['opens'].get(symbol, float('nan')))
        if (position['direction'] != 1 or position['leverage'] != 1
                or not math.isfinite(qty) or qty <= 0 or not math.isfinite(opening) or opening <= 0):
            raise ValueError('Actual unlevered long quantity and observed execution open required')
        delivery = locked.get(symbol)
        protected = float(delivery['size']) if delivery else 0.
        if delivery and (delivery['date'] != execution or not 0 < protected <= qty):
            raise ValueError('Exact current modeled native delivery lot required')
        owned = qty - protected
        row = features.get(symbol)
        if row is None and owned > 1e-9:
            raise ValueError('Unknown nonmember strategy ownership')
        known = row is not None and math.isfinite(row['rsi2'])
        # Trend/VIX are entry gates only. Unknown RSI forces a declared exit.
        keep = owned > 1e-9 and known and row['rsi2'] <= 65
        if keep:
            survivors.add(symbol)
        target_qty = protected + (owned if keep else 0.)
        if target_qty > 0:
            weights[symbol] = target_qty * opening / nav
    if len(survivors) > 10:
        raise ValueError('More than ten actual source-owned positions')
    candidates = []
    for symbol, row in features.items():
        if symbol in positions or symbol in locked or not row['entry_eligible'] or not row['above_ma200']:
            continue
        rsi, previous = row['rsi2'], row['previous_rsi2']
        if not math.isfinite(rsi):
            continue
        if policy == 'cumulative_rsi':
            entry = math.isfinite(previous) and rsi + previous < 35
        else:
            entry = rsi < 30
            if policy == 'vix_rsi':
                entry = (entry and math.isfinite(row['vix_rsi2']) and row['vix_rsi2'] > 90
                         and math.isfinite(row['vix_open']) and math.isfinite(row['vix_previous_close'])
                         and row['vix_open'] > row['vix_previous_close'])
        if entry:
            candidates.append(symbol)
    new = sorted(candidates, key=lambda s: (features[s]['rsi2'], s))[:10-len(survivors)]
    retained = sum(weights.values())
    if retained > 1 + 1e-9:
        raise ValueError('Native retained positions exceed unlevered budget')
    budget = max(0., min(cash / nav, 1 - retained))
    if new and budget > 0:
        weights.update(dict.fromkeys(new, budget / len(new)))
    return weights
