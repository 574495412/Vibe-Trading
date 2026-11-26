"""Native execution helper for opt-in US cash day-unit orders.

This helper holds identity/protection only. All funded accounting is committed
by the owning native engine's open/increase/reduction/close methods.
"""
from collections import defaultdict
from copy import deepcopy
import json
import math
import pandas as pd
from fractions import Fraction
from backtest.engines.base import _OpenOrder


class CashUnitOrders:
    def __init__(self, engine, *, limits=None, split_rebase=False, compact=False, cash_merger_retirement=False):
        self.engine = engine
        self.books = {}
        self.pending = []
        self.seen = set()
        self._internal_close = False
        self.split_rebase = split_rebase
        self.compact = compact
        self.cash_merger_retirement = cash_merger_retirement
        self.retired_cash_claim_ids = set()
        self.limits = deepcopy(limits)
        if limits is not None:
            if (not isinstance(limits,dict) or set(limits)!={'market','close','loose','direction','groups'}
                    or any(type(limits[k]) is not int or limits[k]<1 for k in ['market','close','loose','direction'])
                    or not isinstance(limits['groups'],dict)):
                raise ValueError('Explicit native unit limits/groups required')
            for symbol,groups in limits['groups'].items():
                if (not isinstance(symbol,str) or not isinstance(groups,dict) or set(groups)!={'close','loose'}
                        or any(not isinstance(v,str) or not 1<=len(v)<=128 for v in groups.values())):
                    raise ValueError('Exact bounded native unit risk groups required')

    def allowed(self,symbol):
        if self.limits is None: return True
        limits=self.limits;groups=limits['groups'];own=groups[symbol]
        counts=dict(market=0,close=0,loose=0,direction=0)
        for key,book in self.books.items():
            n=len(book['units']);counts['direction']+=n
            counts['market']+=n*(key==symbol)
            for group in ['close','loose']:counts[group]+=n*(groups[key][group]==own[group])
        return all(counts[k]<limits[k] for k in counts)

    @staticmethod
    def ceiling_count(book):
        return len(book['units']) if book.get('unit_ceiling_mode')=='live' else book['added_units']

    @staticmethod
    def positive(value):
        return not isinstance(value, bool) and isinstance(value, (int,float)) and math.isfinite(value) and value > 0

    def check_book(self, symbol):
        book = self.books.get(symbol); pos = self.engine.positions.get(symbol)
        if (book is None or pos is None or pos.direction != 1
                or book['entry_time'] != pos.entry_time.isoformat()
                or sum(u['quantity'] for u in book['units']) != pos.size):
            raise ValueError(f'UNKNOWN_NATIVE_UNIT_IDENTITY:{symbol}')
        return book

    def observe(self, timestamp, *, bootstrap=False):
        e = self.engine
        if set(self.books) != set(e.positions):
            raise ValueError('UNKNOWN_NATIVE_UNIT_POSITION_SET')
        bars = {s:f.loc[timestamp].to_dict() for s,f in e._day_frames.items() if timestamp in f.index}
        positions = {}; equity = float(e.capital)
        for symbol,pos in e.positions.items():
            book = self.check_book(symbol); bar = e._day_bar(symbol,timestamp,required=True)
            equity += pos.size*float(bar['close'])
            positions[symbol] = dict(size=pos.size,entry_time=pos.entry_time.isoformat(),entry_price=pos.entry_price,
                held_bars=e._bar_idx-pos.entry_bar_idx+1,campaign=deepcopy(book))
        state = dict(equity=equity,available_cash=float(e.available_cash(timestamp)),positions=positions,bootstrap=bootstrap)
        requests = e._day_planner(deepcopy(bars),deepcopy(state),timestamp)
        if not isinstance(requests,list) or len(requests)>2048: raise ValueError('Bounded unit order list required')
        orders = []; keys = set(); ids = set()
        for original in requests:
            if not isinstance(original,dict): raise ValueError('Unit order dictionary required')
            r = deepcopy(original); kind = r.get('kind'); symbol = r.get('symbol'); identifier = r.get('id')
            if kind not in {'unit_ladder','unit_exit'} or symbol not in e._day_codes: raise ValueError('Unsupported unit order kind/symbol')
            if not isinstance(identifier,str) or not 1<=len(identifier)<=160 or identifier in self.seen or identifier in ids: raise ValueError('Unique unit order ID required')
            if (symbol,kind) in keys: raise ValueError('Duplicate unit kind/symbol')
            keys.add((symbol,kind)); ids.add(identifier)
            held = symbol in positions
            if held:
                if r.get('campaign_id') != self.books[symbol]['id']: raise ValueError('Exact funded unit campaign required')
            elif 'campaign_id' in r or kind=='unit_exit': raise ValueError('Unit campaign must exist for exit/add')
            if kind=='unit_ladder':
                allowed = {'kind','symbol','id','campaign_id','quantity','price','step_distance','protective_distance','stop_raise_distance','max_units','unit_risk_budget','unit_cash_budget','intraday_ordering','metadata','unit_ceiling_mode'}
                mode=r.setdefault('unit_ceiling_mode','cumulative')
                if mode not in ('cumulative','live'):raise ValueError('Explicit supported unit ceiling mode required')
                if self.limits is not None and symbol not in self.limits['groups']:raise ValueError('Missing native unit risk group')
                if isinstance(r.get('quantity'),bool) or type(r.get('quantity')) is not int or r['quantity']<1: raise ValueError('Positive integer unit intent required')
                for field in ['price','step_distance','protective_distance','stop_raise_distance']:
                    if not self.positive(r.get(field)): raise ValueError('Finite positive unit trigger/distances required')
                if r['stop_raise_distance']>r['step_distance'] or r['protective_distance']<=r['step_distance'] or r['protective_distance']>=r['price']: raise ValueError('Consistent positive unit protection geometry required')
                maximum = r.get('max_units')
                if type(maximum) is not int or not 1<=maximum<=4: raise ValueError('At most four funded units required')
                if held:
                    book = self.books[symbol]
                    if maximum != book['max_units']: raise ValueError('Campaign unit ceiling cannot change')
                    if mode != book.get('unit_ceiling_mode','cumulative'):raise ValueError('Campaign ceiling mode cannot change')
                    expected = book['last_fill']+r['step_distance']
                    if not math.isclose(r['price'],expected,rel_tol=1e-12,abs_tol=1e-12): raise ValueError('Add trigger must reference last actual fill')
                for field in ['unit_risk_budget','unit_cash_budget']:
                    if field in r and not self.positive(r[field]): raise ValueError('Finite positive per-unit budget required')
                if r.setdefault('intraday_ordering','reject') not in ('reject','adds_then_stops'): raise ValueError('Explicit unit intraday chronology required')
                metadata = r.setdefault('metadata',{})
                if not isinstance(metadata,dict) or len(json.dumps(metadata,allow_nan=False))>4096: raise ValueError('Bounded finite unit metadata required')
            else:
                allowed = {'kind','symbol','id','campaign_id','mode','price'}
                if r.get('mode') not in ('open','stop'): raise ValueError('Unit exit open/stop mode required')
                if r['mode']=='stop' and not self.positive(r.get('price')): raise ValueError('Finite positive unit exit trigger required')
                if r['mode']=='open' and 'price' in r: raise ValueError('Open unit exit has no trigger')
            if set(r)-allowed: raise ValueError('Unknown unit order fields')
            r['observed_at'] = timestamp.isoformat(); orders.append(r)
        self.seen.update(ids); self.pending = orders
        e._day_journal.append(dict(event='unit_plan',date=str(timestamp.date()),bootstrap=bootstrap,
            equity=equity,available_cash=state['available_cash'],positions=deepcopy(positions),orders=deepcopy(orders)))

    def on_native_close(self,symbol,timestamp,reason):
        if self._internal_close: return
        book = self.books.pop(symbol,None)
        if book:
            self.engine._day_journal.append(dict(event='unit_native_close',date=str(timestamp.date()),symbol=symbol,
                campaign_id=book['id'],units=deepcopy(book['units']),reason=reason,fill_count=len(self.engine.fill_records)))

    def _retire_known_cash_mergers(self,timestamp):
        """Consume existing native custody evidence;never credit cash or add fills."""
        e=self.engine;day=str(timestamp.date());retirements=[]
        for symbol,book in self.books.items():
            if symbol in e.positions:continue
            records=[r for r in e._action_journal if r.get('symbol')==symbol
                and r.get('processed_session')==day and r.get('us_known_cash_merger_contract')is True
                and r.get('kind')=='merger']
            if len(records)!=1:raise ValueError(f'UNKNOWN_NATIVE_UNIT_CASH_MERGER_ACTION:{symbol}:{day}')
            record=records[0];identity=record.get('cash_entitlement_id')
            claims=[r for r in e._known_cash_merger_claims if r.get('cash_entitlement_id')==identity]
            receivables=[r for r in e._cash_receivables if r.get('cash_entitlement_id')==identity
                and r.get('symbol')==symbol and r.get('kind')=='known_merger_cash']
            if (not isinstance(identity,str)or identity in self.retired_cash_claim_ids
                    or identity not in e._known_cash_merger_ids or symbol not in e._terminated
                    or len(claims)!=1 or len(receivables)!=1):
                raise ValueError(f'UNKNOWN_NATIVE_UNIT_CASH_MERGER_IDENTITY:{symbol}:{day}')
            claim=claims[0];receipt=receivables[0]
            units=book['units'];quantity=sum(u['quantity']for u in units)
            if (not units or any(type(u['quantity'])is not int or u['quantity']<=0 for u in units)
                    or quantity!=record.get('held_size')or quantity!=claim.get('parent_quantity')
                    or claim.get('symbol')!=symbol or claim.get('processing_date')!=day
                    or record.get('known_cash_entitlement')!=claim
                    or claim.get('cash_currency')!='USD'or claim.get('payment_verified')is not False
                    or claim.get('payment_date')is not None or claim.get('payment_status')!='unconfirmed'
                    or claim.get('spendable_cash')!=0. or receipt.get('date')is not None
                    or not self.positive(claim.get('principal_amount'))
                    or receipt.get('amount')!=claim['principal_amount']):
                raise ValueError(f'UNKNOWN_NATIVE_UNIT_CASH_MERGER_CUSTODY:{symbol}:{day}')
            retirements.append((symbol,book,claim))
        # Validate the whole set before changing any unit identity. Native cash,
        # claim marks,settlement,trade records and fills are never modified here.
        for symbol,book,claim in retirements:
            cancelled=[r for r in self.pending if r['symbol']==symbol]
            self.pending=[r for r in self.pending if r['symbol']!=symbol]
            self.books.pop(symbol);self.retired_cash_claim_ids.add(claim['cash_entitlement_id'])
            e._day_journal.append(dict(event='unit_known_cash_merger_retirement',date=day,symbol=symbol,
                campaign_id=book['id'],units=deepcopy(book['units']),native_claim=deepcopy(claim),
                cancelled_order_ids=[r['id']for r in cancelled],actual_fill_count=len(e.fill_records),
                no_new_cash_or_fills=True))

    def _sell(self,symbol,units,raw,timestamp,reason):
        e = self.engine; book = self.check_book(symbol); pos = e.positions[symbol]
        qty = sum(u['quantity'] for u in units); first = len(e.fill_records)
        e._active_symbol = symbol; price = e.apply_slippage(raw,-1)
        e._day_active_order = dict(kind='unit_'+reason)
        try:
            if qty == pos.size:
                self._internal_close = True
                e._close_position(symbol,price,timestamp,'cash_day_unit_'+reason)
            else:
                order = e._plan_reduction(pos,pos.size-qty,price)
                e._execute_partial_reduction(order,timestamp,reason='cash_day_unit_'+reason)
        finally:
            self._internal_close = False; e._day_active_order = None
        closed = {u['id'] for u in units}; book['units'] = [u for u in book['units'] if u['id'] not in closed]
        e._day_journal.append(dict(event='unit_sell',date=str(timestamp.date()),symbol=symbol,campaign_id=book['id'],
            units=deepcopy(units),raw_fill_price=raw,execution_price=price,reason=reason,first_fill_index=first,fill_count=len(e.fill_records)-first))
        if not book['units']: self.books.pop(symbol)
        else: self.check_book(symbol)

    def _stops(self,symbol,bar,timestamp,exit_order,*,opening):
        if symbol not in self.books: return
        e = self.engine; book = self.check_book(symbol); op = float(bar['open']); low = float(bar['low'])
        full_open = exit_order is not None and exit_order['mode']=='open'
        if full_open:
            self._sell(symbol,deepcopy(book['units']),op,timestamp,'channel_open'); return
        levels = defaultdict(list)
        for unit in book['units']:
            level = max(unit['stop'],exit_order['price'] if exit_order is not None else 0.)
            if (op if opening else low) <= level:
                # Opening gaps are resolved before any buys. A stop created or
                # raised by an intraday fill cannot execute at the earlier open.
                raw = min(op,level) if opening else level
                levels[raw].append(deepcopy(unit))
        for raw in sorted(levels,reverse=True): self._sell(symbol,levels[raw],raw,timestamp,'stop')

    def _preflight(self,order,bar,timestamp,exit_order):
        """Reject unresolved add/stop paths before any commitment on this bar."""
        e = self.engine; symbol = order['symbol']; book = self.books.get(symbol)
        if book and order.get('campaign_id') != book['id']: return
        op,high,low = [float(bar[k]) for k in ['open','high','low']]
        if book and exit_order is not None and (exit_order['mode']=='open' or op<=exit_order['price']): return
        if book and any(op<=u['stop'] for u in book['units']):
            # Native opening exits precede adds;remaining identity is checked later.
            if all(op<=u['stop'] for u in book['units']): return
        e._active_symbol = symbol
        stops = [u['stop'] for u in book['units'] if op>u['stop']] if book else []
        count = self.ceiling_count(book) if book else 0; trigger = order['price']; intraday = False
        cash = float(e.available_cash(timestamp))
        if not self.allowed(symbol):return
        while count < order['max_units'] and high >= trigger:
            price = e.apply_slippage(max(op,trigger),1)
            if price <= order['protective_distance']: raise ValueError('UNKNOWN_NATIVE_UNIT_NONPOSITIVE_STOP')
            size = order['quantity']
            if 'unit_risk_budget' in order: size = min(size,math.floor(order['unit_risk_budget']/order['protective_distance']))
            if 'unit_cash_budget' in order: size = min(size,math.floor(order['unit_cash_budget']/price))
            if size<1 or cash < price+e.calc_commission(1,price,1,True): break
            # A positive feasible unit exists;upper-bound quantity is sufficient
            # for path rejection. Actual native cash fitting still owns commits.
            intraday |= op < trigger
            stops = [x+order['stop_raise_distance'] for x in stops]+[price-order['protective_distance']]
            exit_level = exit_order['price'] if exit_order is not None else 0.
            if intraday and low<=max(max(stops),exit_level) and order['intraday_ordering']=='reject':
                raise ValueError(f'UNKNOWN_NATIVE_UNIT_INTRADAY_ORDERING:{symbol}:{timestamp}')
            cash -= min(cash,size*price+e.calc_commission(size,price,1,True))
            trigger = price+order['step_distance']; count += 1

    def _ladder(self,order,bar,timestamp,*,opening):
        e = self.engine; symbol = order['symbol']; book = self.books.get(symbol)
        record = dict(event='unit_resolve',date=str(timestamp.date()),phase='opening' if opening else 'intraday',order=deepcopy(order),first_fill_index=len(e.fill_records),fill_count=0)
        if self.compact:record['order_id']=record.pop('order')['id']
        e._day_journal.append(record)
        if ('campaign_id' in order and (book is None or book['id'] != order['campaign_id'])) or (book is not None and 'campaign_id' not in order and book['id'] != order['id']):
            record['status']='cancel_campaign_changed'; return
        e._active_symbol = symbol; trigger = order['price']
        if not opening and book is not None and book['units'][-1]['entry_time']==timestamp.isoformat():
            trigger=book['last_fill']+order['step_distance']
        while float(bar['high'])>=trigger and (not opening or float(bar['open'])>=trigger) and (self.ceiling_count(book) if book else 0)<order['max_units'] and self.allowed(symbol):
            raw = max(float(bar['open']),trigger); price = e.apply_slippage(raw,1); size = order['quantity']
            if 'unit_risk_budget' in order: size = min(size,math.floor(order['unit_risk_budget']/order['protective_distance']))
            if 'unit_cash_budget' in order: size = min(size,math.floor(order['unit_cash_budget']/price))
            if size<1: break
            planned = _OpenOrder(symbol=symbol,direction=1,price=price,size=float(size),leverage=1.,
                margin=e._calc_margin(symbol,size,price,1.),commission=e.calc_commission(size,price,1,True))
            fitted = [planned] if planned.cost<=e.available_cash(timestamp)+1e-9 else e._fit_rebalance_opens([planned],[],timestamp)
            if not fitted: break
            candidate = fitted[0]
            e._day_active_order = dict(kind='unit_add' if book else 'unit_entry')
            try:
                if book: e._execute_position_increase(candidate,timestamp)
                else: e._execute_open_order(candidate,timestamp)
            finally: e._day_active_order = None
            if book is None:
                book = dict(id=order['id'],entry_time=timestamp.isoformat(),metadata=deepcopy(order['metadata']),max_units=order['max_units'],unit_ceiling_mode=order['unit_ceiling_mode'],added_units=0,last_fill=price,units=[])
                self.books[symbol]=book
            for old in book['units']: old['stop'] += order['stop_raise_distance']
            book['added_units'] += 1; book['last_fill']=price
            unit = dict(id=order['id']+':'+str(book['added_units']),quantity=int(candidate.size),entry_price=price,
                entry_time=timestamp.isoformat(),stop=price-order['protective_distance'])
            book['units'].append(unit); self.check_book(symbol)
            e._day_journal.append(dict(event='unit_add',date=str(timestamp.date()),symbol=symbol,campaign_id=book['id'],
                unit=deepcopy(unit),units_after=deepcopy(book['units']),raw_fill_price=raw,execution_price=price,fill_index=len(e.fill_records)-1))
            trigger = price+order['step_distance']
        record.update(fill_count=len(e.fill_records)-record['first_fill_index'],status='filled' if len(e.fill_records)>record['first_fill_index'] else 'expire_untouched_or_budget_or_unit_limit')

    def execute(self,timestamp):
        e = self.engine
        if self.cash_merger_retirement:self._retire_known_cash_mergers(timestamp)
        rebased=set()
        if self.split_rebase:
            for symbol,book in self.books.items():
                events=[x for x in e._cash_events if x['symbol']==symbol and x['kind']not in {'dividend','cash_dividend'}and x['date']==str(timestamp.date())]
                if not events:continue
                if len(events)!=1 or events[0]['kind']!='split':raise ValueError('UNKNOWN_NATIVE_UNIT_ACTION_REBASE')
                ratio=Fraction(str(events[0]['ratio']))
                sizes=[Fraction(u['quantity'])*ratio for u in book['units']]
                if ratio<1 or any(n.denominator!=1 for n in sizes) or symbol not in e.positions or sum(sizes)!=e.positions[symbol].size:
                    raise ValueError('UNKNOWN_NATIVE_UNIT_SPLIT_ENTITLEMENT')
                scale=float(ratio)
                for unit,size in zip(book['units'],sizes,strict=True):
                    unit['quantity']=int(size);unit['entry_price']/=scale;unit['stop']/=scale
                book['last_fill']/=scale
                for order in self.pending:
                    if order['symbol']!=symbol:continue
                    if 'quantity'in order:
                        quantity=Fraction(order['quantity'])*ratio
                        if quantity.denominator!=1:raise ValueError('UNKNOWN_NATIVE_UNIT_PENDING_SPLIT_ENTITLEMENT')
                        order['quantity']=int(quantity)
                    for field in ['price','step_distance','protective_distance','stop_raise_distance']:
                        if field in order:order[field]/=scale
                rebased.add(symbol)
                e._day_journal.append(dict(event='unit_split_rebase',date=str(timestamp.date()),symbol=symbol,ratio=scale,units=deepcopy(book['units'])))
        if set(self.books)!=set(e.positions): raise ValueError('UNKNOWN_NATIVE_UNIT_POSITION_SET')
        exits = {r['symbol']:r for r in self.pending if r['kind']=='unit_exit'}
        bars = {}
        for symbol in set(self.books)|{r['symbol'] for r in self.pending}:
            held = symbol in self.books
            if held: self.check_book(symbol)
            events = [x for x in e._cash_events if x['symbol']==symbol and x['kind'] not in {'dividend','cash_dividend'} and x['date']==str(timestamp.date())]
            if events:
                if held and symbol not in rebased: raise ValueError(f'UNKNOWN_NATIVE_UNIT_CORPORATE_ACTION:{symbol}:{timestamp}')
                if not held:bars[symbol]=None; continue
            bars[symbol]=e._day_bar(symbol,timestamp,required=held)
            if bars[symbol] is not None:
                e._active_symbol=symbol
                if not e.can_execute(symbol,0 if held else 1,bars[symbol]):
                    if held: raise ValueError(f'UNKNOWN_NATIVE_UNIT_EXIT_BLOCKED:{symbol}:{timestamp}')
                    bars[symbol]=None
        for r in self.pending:
            if pd.Timestamp(r['observed_at'])>=timestamp: raise ValueError('Unit plan must precede execution')
            if r['kind']=='unit_ladder' and bars[r['symbol']] is not None: self._preflight(r,bars[r['symbol']],timestamp,exits.get(r['symbol']))
        # All opening sales precede entries. The native owner still locks proceeds.
        for symbol in sorted(list(self.books)): self._stops(symbol,bars[symbol],timestamp,exits.get(symbol),opening=True)
        ladders = [r for r in self.pending if r['kind']=='unit_ladder']
        ladders.sort(key=lambda r:0 if bars[r['symbol']] is not None and float(bars[r['symbol']]['open'])>=r['price'] else 1)
        for opening in [True,False]:
            for r in ladders:
                if bars[r['symbol']] is None:
                    if opening: e._day_journal.append(dict(event='unit_cancel',date=str(timestamp.date()),order=r,reason='unheld_missing_quote_or_market_rule_or_action'))
                else: self._ladder(r,bars[r['symbol']],timestamp,opening=opening)
        for symbol in sorted(list(self.books)): self._stops(symbol,bars[symbol],timestamp,exits.get(symbol),opening=False)
        self.pending=[]
