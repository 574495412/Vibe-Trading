"""Isolated retrospective adapter: gross merger rights are never spendable cash.

This does not change the ledger used by the forward accounts. Recognition time
is the disclosed completion filing's availability, not an invented legal clock
or broker payment date. No merger payment event is implemented without evidence.
"""
from __future__ import annotations

from ..cross_market_promotion_20261104.paper_ledger import Ledger, D, instant, plain


class MergerLedger(Ledger):
    def __init__(self, policy):
        super().__init__(policy)
        self.retired = {}

    def snapshot(self):
        return {**super().snapshot(), 'retired': plain(self.retired)}

    def _apply(self, event):
        kind = event['kind']
        if kind == 'target' and any(D(event['weights'].get(s, 0)) for s in self.retired):
            raise ValueError('Retired security cannot receive a new target')
        if kind != 'cash_merger_entitlement':
            return super()._apply(event)

        contract = self.policy['cash_merger_contract']
        symbol = event['symbol']
        if symbol != contract['symbol'] or symbol not in self.positions:
            raise ValueError('Unsupported merger identity')
        if symbol in self.retired:
            raise ValueError('Merger already recognized')
        if any(o.request.symbol == symbol for o in self.book.open_orders()):
            raise ValueError('Resolve outstanding merger-security orders first')
        if (event['source_sha256'] != contract['completion_source_sha256'] or
                event['recognized_at'] != contract['recognized_at'] or
                D(event['gross_per_share']) != D(contract['gross_per_share']) or
                D(event['eligible_quantity']) != self.positions[symbol]):
            raise ValueError('Merger differs from frozen source, time, right, or holdings')
        boundary = instant(event['recognized_at'])
        if not instant(self.last_financial_at) <= boundary <= instant(event['known_at']):
            raise ValueError('Merger recognition is future or out of economic order')

        # Reuse common receipt/identity checks without producing a fake market mark.
        # Ledger.apply records only the original merger event in the hash chain.
        super()._apply({**event, 'kind': 'source_checkpoint'})
        self.last_financial_at = boundary.isoformat()
        for key, receipt in list(self.receivables.items()):
            if receipt['kind'] == 'sale' and instant(receipt['due_at']) <= boundary:
                self.cash += receipt['amount']
                del self.receivables[key]
        quantity = self.positions[symbol]
        self.positions[symbol] = D(0)
        self.marks.pop(symbol, None)
        self.receivables[event['id']] = {
            'kind': 'cash_merger_gross', 'amount': quantity * D(event['gross_per_share']),
            'due_at': None, 'symbol': symbol, 'eligible_quantity': quantity,
            'gross_per_share': D(event['gross_per_share']), 'spendable': False,
            'net_withholding_and_fees_verified': False,
        }
        self.retired[symbol] = {'event_id': event['id'], 'recognized_at': event['recognized_at'],
                                'exact_legal_effective_clock': None, 'broker_payment_at': None}
