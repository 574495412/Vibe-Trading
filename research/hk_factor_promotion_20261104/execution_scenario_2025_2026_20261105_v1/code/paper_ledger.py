"""Long-only research ledger using Vibe's native order lifecycle.

No network or broker. Adapter-supplied prices are modeled fills, not venue
confirmations. This module cannot grant economic admission to a strategy.
"""
from __future__ import annotations

import copy
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, localcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

NATIVE = Path(__file__).resolve().parents[2] / 'src/tools/paper_trade/order_lifecycle.py'
spec = importlib.util.spec_from_file_location('vibe_research_native_order_lifecycle', NATIVE)
native = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = native
spec.loader.exec_module(native)


def D(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError('Nonfinite financial input')
    return result


def instant(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Timezone required')
    return result.astimezone(timezone.utc)


def plain(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    return value


def digest(value):
    return hashlib.sha256(json.dumps(plain(value), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def floor_quantity(value, step):
    if step <= 0:
        raise ValueError('Positive share/lot step required')
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


class Ledger:
    def __init__(self, policy):
        if policy.get('orders_enabled') is not False or policy.get('mode') != 'research_validation_paper':
            raise ValueError('Only research paper mode, real orders disabled')
        symbols = policy['symbols']
        if not symbols or len(set(symbols)) != len(symbols):
            raise ValueError('A fixed unique universe is required')
        self.policy = copy.deepcopy(policy)
        self.cash = D(policy['initial_cash'])
        if self.cash <= 0 or not 0 < D(policy['max_target_gross']) <= 1:
            raise ValueError('Positive capital and unlevered target required')
        if not 0 <= D(policy['fee_bps']) < 10000 or D(policy['minimum_fee']) < 0:
            raise ValueError('Invalid fee model')
        instant(policy['created_at'])
        self.positions = dict.fromkeys(symbols, Decimal(0))
        self.receivables, self.marks, self.schedules = {}, {}, {}
        self.entitlements = {}
        self.book = native.OrderBook()
        self.events, self.seen, self.fills, self.curve = [], {}, [], []
        self.last_known_at = policy['created_at']
        self.last_execution_at = policy['created_at']
        self.last_financial_at = policy['created_at']
        self.head = digest({'policy': policy, 'native_sha256': hashlib.sha256(NATIVE.read_bytes()).hexdigest()})

    def equity(self):
        if any(q and s not in self.marks for s, q in self.positions.items()):
            return None
        return self.cash + sum((q * self.marks.get(s, 0) for s, q in self.positions.items()), Decimal(0)) + sum((r['amount'] for r in self.receivables.values()), Decimal(0))

    def snapshot(self):
        return plain({'policy': self.policy, 'cash': self.cash, 'positions': self.positions,
                      'receivables': self.receivables, 'marks': self.marks,
                      'orders': {k: asdict(v) for k, v in self.book.orders.items()},
                      'schedules': self.schedules, 'fills': self.fills, 'curve': self.curve,
                      'entitlements': self.entitlements,
                      'last_known_at': self.last_known_at, 'event_count': len(self.events),
                      'last_execution_at': self.last_execution_at,
                      'last_financial_at': self.last_financial_at,
                      'head': self.head, 'equity': self.equity(),
                      'promotion': 'NOT_PROMOTED', 'orders_enabled': False,
                      'fill_meaning': 'MODEL_ONLY_NOT_VENUE_CONFIRMATION'})

    def apply(self, event):
        key = event['id']; fingerprint = digest(event)
        if key in self.seen:
            if self.seen[key] != fingerprint:
                raise ValueError('Event ID reused with different content')
            return self.snapshot()
        # Transactional: a rejected fill or invalid source leaves no half-trade.
        candidate = copy.deepcopy(self)
        with localcontext() as context:
            context.prec = 40
            candidate._apply(event)
        candidate.seen[key] = fingerprint
        candidate.events.append(copy.deepcopy(event))
        candidate.head = digest({'previous': self.head, 'event': fingerprint})
        self.__dict__ = candidate.__dict__
        return self.snapshot()

    def _marks(self, event):
        values = event['marks']
        if set(values) - set(self.positions):
            raise ValueError('Unknown symbol')
        # Missing marks become unknown, never silently retain yesterday's price.
        self.marks = {s: D(p) for s, p in values.items() if p is not None}
        if any(p <= 0 for p in self.marks.values()):
            raise ValueError('Nonpositive mark')

    def _apply(self, event):
        now = instant(event['known_at'])
        if now < instant(self.last_known_at) or now < instant(self.policy['created_at']):
            raise ValueError('Backdated event')
        if not event.get('source_sha256') or len(event['source_sha256']) != 64:
            raise ValueError('Source receipt hash required')
        self.last_known_at = event['known_at']
        kind = event['kind']
        clock_field = {'fill':'execution_at', 'mark':'valuation_at',
                       'dividend_entitlement':'entitlement_at', 'close_session':'session_close_at'}.get(kind)
        financial = instant(event.get(clock_field, event['known_at'])) if clock_field else now
        if kind=='source_checkpoint':financial=instant(self.last_financial_at)
        if financial > now:
            raise ValueError('Future economic event')
        if financial < instant(self.last_financial_at):
            raise ValueError('Out-of-order financial event')
        self.last_financial_at = financial.isoformat()
        # These are explicitly modeled settlements, not broker acknowledgments.
        for key, value in list(self.receivables.items()):
            if value['kind'] == 'sale' and instant(value['due_at']) <= financial:
                self.cash += value['amount']; del self.receivables[key]
        if kind == 'mark':
            self._marks(event)
            self.curve.append({'known_at': event['known_at'], 'equity': self.equity()})
        elif kind == 'target':
            if self.book.open_orders():
                raise ValueError('Existing day orders must be settled or canceled first')
            self._marks(event)
            equity = self.equity()
            if equity is None:
                raise ValueError('Missing held-position mark')
            signal, execute, expires = map(instant, (event['signal_at'], event['execute_at'], event['expires_at']))
            if not signal <= now < execute <= expires:
                raise ValueError('Signal must be recorded before its future execution window')
            weights = {s: D(w) for s, w in event['weights'].items()}
            if set(weights) != set(self.positions) or any(w < 0 for w in weights.values()) or sum(weights.values()) > D(self.policy['max_target_gross']):
                raise ValueError('Fixed-universe long-only target exceeds gross budget')
            for s in self.positions:
                rule = event['rules'][s]
                if instant(rule['known_at']) > now or not instant(rule['valid_from']) <= execute < instant(rule['valid_until']):
                    raise ValueError('Lot rules unavailable for execution window')
                step = D(rule['step'])
                if s not in self.marks and (weights[s] or self.positions[s]):
                    raise ValueError('Target price unavailable')
                target = floor_quantity(equity * weights[s] / self.marks[s], step) if weights[s] else Decimal(0)
                delta = target - self.positions[s]
                qty = floor_quantity(abs(delta), step)
                if not qty:
                    continue
                order_id = event['id'] + ':' + s
                request = native.OrderRequest(s, 'buy' if delta > 0 else 'sell', qty, order_id=order_id)
                self.book.submit(request); self.book.activate(order_id)
                self.schedules[order_id] = {'execute_at': event['execute_at'], 'expires_at': event['expires_at'], 'rule': copy.deepcopy(rule)}
        elif kind == 'fill':
            order = self.book.get(event['order_id'])
            if order is None:
                raise ValueError('No previously recorded order')
            schedule = self.schedules[event['order_id']]
            execution = instant(event['execution_at'])
            if not instant(schedule['execute_at']) <= execution <= instant(schedule['expires_at']) or execution > now:
                raise ValueError('Fill outside recorded execution window')
            if execution < instant(self.last_execution_at):
                raise ValueError('Out-of-order economic execution')
            if not instant(schedule['rule']['valid_from']) <= execution < instant(schedule['rule']['valid_until']):
                raise ValueError('Lot rules expired before fill')
            price, qty = D(event['price']), D(event['quantity'])
            step = D(schedule['rule']['step'])
            if price <= 0 or qty <= 0 or floor_quantity(qty, step) != qty or qty > D(event['observed_capacity']):
                raise ValueError('Invalid quantity, lot size, price, or capacity')
            if qty > order.request.qty - order.filled_qty:
                raise ValueError('Overfill')
            if qty < D(schedule['rule'].get('min_qty', step)) or ('max_qty' in schedule['rule'] and qty > D(schedule['rule']['max_qty'])):
                raise ValueError('Quantity outside rule bounds')
            notional = price * qty
            if notional < D(schedule['rule'].get('min_notional', '0')):
                raise ValueError('Below minimum notional')
            fee = max(D(self.policy['minimum_fee']), notional * D(self.policy['fee_bps']) / 10000)
            symbol = order.request.symbol
            if order.request.side == 'buy':
                if notional + fee > self.cash:
                    raise ValueError('Insufficient settled cash')
                self.cash -= notional + fee; self.positions[symbol] += qty
            else:
                if qty > self.positions[symbol] or self.cash + notional - fee < 0:
                    raise ValueError('Short position or fee borrowing')
                due = instant(event['settles_at'])
                if due < execution:
                    raise ValueError('Invalid sale settlement')
                self.positions[symbol] -= qty
                # The fee is paid now; proceeds may not fund other trades yet.
                if due <= financial:
                    self.cash += notional - fee
                else:
                    if fee > self.cash:
                        raise ValueError('Minimum fee exceeds settled cash')
                    self.cash -= fee
                    self.receivables[event['id']] = {'kind': 'sale', 'amount': notional, 'due_at': event['settles_at']}
            self.book.fill(event['order_id'], qty, price)
            self.last_execution_at = event['execution_at']
            self.fills.append({**event, 'fee': fee, 'model_only': True})
        elif kind == 'dividend_entitlement':
            symbol = event['symbol']; eligible = D(event['eligible_quantity'])
            boundary = instant(event['entitlement_at'])
            entitlement_key = symbol + ':' + boundary.isoformat()
            if entitlement_key in self.entitlements:
                raise ValueError('Duplicate or revised dividend entitlement')
            held = Decimal(0)
            for fill in self.fills:
                order = self.book.get(fill['order_id']).request
                if order.symbol == symbol and instant(fill['execution_at']) < boundary:
                    held += D(fill['quantity']) * (1 if order.side == 'buy' else -1)
            if not instant(self.policy['created_at']) <= boundary <= now or symbol not in self.positions or eligible != held or D(event['net_per_share']) < 0:
                raise ValueError('Dividend entitlement does not match ownership at its boundary')
            self.receivables[event['id']] = {'kind': 'dividend', 'amount': eligible * D(event['net_per_share']), 'due_at': None}
            self.entitlements[entitlement_key] = event['id']
        elif kind == 'dividend_payment':
            receipt = self.receivables.get(event['entitlement_id'])
            if not receipt or receipt['kind'] != 'dividend' or D(event['amount']) != receipt['amount']:
                raise ValueError('Unknown or inconsistent dividend payment')
            self.cash += receipt['amount']; del self.receivables[event['entitlement_id']]
        elif kind == 'close_session':
            if any(now < instant(self.schedules[o.order_id]['expires_at']) for o in self.book.open_orders()):
                raise ValueError('Cannot expire orders before their window ends')
            self.book.settle_day()
        elif kind == 'source_checkpoint':
            pass  # Persist consumption without inventing a later market valuation.
        else:
            raise ValueError('Unsupported event; corporate actions require explicit handling')
        if self.cash < 0 or any(q < 0 for q in self.positions.values()):
            raise ValueError('Negative cash or short position')

    @classmethod
    def restore(cls, policy, events, expected_snapshot):
        ledger = cls(policy)
        for event in events:
            ledger.apply(event)
        if ledger.snapshot() != expected_snapshot:
            raise ValueError('Checkpoint differs from full event replay')
        return ledger
