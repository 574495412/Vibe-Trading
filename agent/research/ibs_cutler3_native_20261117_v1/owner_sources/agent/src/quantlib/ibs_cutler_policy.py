"""Fixed IBS/Cutler RSI source states as native cash day-order requests.

This module plans orders from completed bars and actual funded state. It does
not compute indicators, maintain a shadow portfolio, or simulate execution.
"""
import math


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return math.nan


class IBSCutlerPolicy:
    """Paper-A independent RSI latch, optionally filtered by current IBS."""

    def __init__(self, policy='ibs_filtered'):
        if policy not in {'ibs_filtered', 'rsi_only'}:
            raise ValueError('Fixed IBS/Cutler policy required')
        self.policy = policy

    def plan(self, bars, state, timestamp):
        day = str(timestamp.date())
        equity = _number(state['equity'])
        if not math.isfinite(equity) or equity <= 0:
            raise ValueError('Known positive native equity required')
        positions = state['positions']
        orders = []
        survivors = 0
        for symbol, pos in sorted(positions.items()):
            row = bars.get(symbol, {})
            rsi = _number(row.get('ibs_rsi'))
            latch = _number(row.get('ibs_latch'))
            if not math.isfinite(rsi) or latch not in (0., 1.):
                raise ValueError(f'UNKNOWN_IBS_CUTLER_HELD_STATE:{symbol}:{day}')
            exit_position = latch == 0.
            if not exit_position and self.policy == 'ibs_filtered':
                ibs = _number(row.get('ibs_ibs'))
                if not math.isfinite(ibs):
                    raise ValueError(f'UNKNOWN_IBS_CUTLER_HELD_IBS:{symbol}:{day}')
                exit_position = ibs > .5
            if exit_position:
                orders.append(dict(id=f'{day}:{symbol}:sell_open',
                    kind='sell_open', symbol=symbol, quantity=int(pos['size']),
                    campaign_id=pos['campaign']['id']))
            else:
                survivors += 1
        if survivors > 10:
            raise ValueError('More than ten actual IBS/Cutler survivors')

        candidates = []
        for symbol, row in bars.items():
            # An exit and reentry cannot be requested for the same funded lot.
            if symbol in positions:
                continue
            rsi = _number(row.get('ibs_rsi'))
            latch = _number(row.get('ibs_latch'))
            ibs = _number(row.get('ibs_ibs'))
            priority = _number(row.get('ibs_priority'))
            close = _number(row.get('close'))
            if (latch != 1. or not math.isfinite(rsi)
                    or not math.isfinite(priority)
                    or not math.isfinite(close) or close <= 0):
                continue
            if self.policy == 'ibs_filtered' and (not math.isfinite(ibs) or ibs > .5):
                continue
            candidates.append((symbol, priority, close, rsi, ibs))
        candidates.sort(key=lambda item: (-item[1], item[0]))
        budget = .1 * equity
        for symbol, priority, close, rsi, ibs in candidates[:10-survivors]:
            quantity = math.floor(budget / close)
            if quantity < 1:
                continue
            metadata = dict(source_decision=day, source_policy=self.policy,
                source_rsi=rsi, source_latch=1., source_priority=priority,
                reference_close=close)
            if math.isfinite(ibs):
                metadata['source_ibs'] = ibs
            orders.append(dict(id=f'{day}:{symbol}:buy_open', kind='buy_open',
                symbol=symbol, quantity=int(quantity), cash_budget=budget,
                metadata=metadata, unit_price_fields=['reference_close']))
        return orders
