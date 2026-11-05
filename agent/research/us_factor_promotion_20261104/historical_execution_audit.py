"""Scenario-specific independent arithmetic, adapted from cross-market independent_audit.

No ledger/fill-engine imports. Adds a separately reconstructed gross cash-merger
claim; the forward auditor remains unchanged.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, localcontext
import fcntl
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def number(v):
    d=Decimal(str(v))
    if not d.is_finite():raise ValueError('Nonfinite financial value')
    return d


def time(v):
    d=datetime.fromisoformat(v.replace('Z','+00:00'))
    if d.tzinfo is None:raise ValueError('Missing timezone')
    return d.astimezone(timezone.utc)


def fingerprint(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def file_sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def reconstruct(policy,events,expected,*,verify_sources=True):
    cash=number(policy['initial_cash']);positions={s:Decimal(0) for s in policy['symbols']}
    marks={};claims={};orders={};curves=[];fills=[];seen={};last_known=time(policy['created_at']);financial=last_known
    fees=Decimal(0);source_hashes={};target_times=[];entitlements={};targets=[];retired={}
    def nav():
        if any(q and s not in marks for s,q in positions.items()):return None
        return cash+sum((q*marks.get(s,0) for s,q in positions.items()),Decimal(0))+sum((v['amount'] for v in claims.values()),Decimal(0))
    with localcontext() as ctx:
        ctx.prec=60
        for e in events:
            eid=e['id'];hash=fingerprint(e)
            if eid in seen:
                if seen[eid]!=hash:raise ValueError('Changed duplicate event')
                continue
            seen[eid]=hash
            if verify_sources:
                source=e['source_path']
                if source not in source_hashes:source_hashes[source]=file_sha(source)
                if source_hashes[source]!=e['source_sha256']:raise ValueError('Recorded source bytes changed')
                if 'benchmark_parent' in e:
                    parent=e['benchmark_parent'];record=Path(parent['record_path'])
                    if file_sha(record)!=parent['record_sha256']:raise ValueError('Parent journal bytes changed')
                    row=json.loads(record.read_text())
                    match=[x for x in row.get('events',[row.get('event')]) if x['id']==parent['event_id']]
                    if len(match)!=1 or fingerprint(match[0])!=parent['target_sha256']:raise ValueError('Parent target mismatch')
                    if any(e[k]!=match[0][k] for k in ['marks','rules','signal_at','execute_at','expires_at','source_path','source_sha256']):
                        raise ValueError('Control uses different candidate execution assumptions')
            known=time(e['known_at']);kind=e['kind']
            if known<last_known:raise ValueError('Receipt chronology reversed')
            last_known=known
            field={'fill':'execution_at','mark':'valuation_at','dividend_entitlement':'entitlement_at','close_session':'session_close_at','cash_merger_entitlement':'recognized_at'}.get(kind)
            effective=time(e.get(field,e['known_at'])) if field else known
            if kind=='source_checkpoint':effective=financial
            if not financial<=effective<=known:raise ValueError('Economic clock reversed or future')
            financial=effective
            for key,claim in list(claims.items()):
                if claim['kind']=='sale' and time(claim['due_at'])<=financial:
                    cash+=claim['amount'];del claims[key]
            if kind in ('target','mark'):
                marks={s:number(v) for s,v in e['marks'].items() if v is not None}
                if set(marks)-set(positions) or any(v<=0 for v in marks.values()):raise ValueError('Invalid marks')
            if kind=='target':
                if any(o['status'] in ('open','held') for o in orders.values()):raise ValueError('Overlapping open targets')
                weights={s:number(v) for s,v in e['weights'].items()}
                if any(weights[s] for s in retired):raise ValueError('Retired security target')
                if set(weights)!=set(positions) or any(w<0 for w in weights.values()) or sum(weights.values())>number(policy['max_target_gross']):raise ValueError('Gross/identity budget')
                if not time(e['signal_at'])<=known<time(e['execute_at'])<=time(e['expires_at']):raise ValueError('Nonprospective target')
                equity=nav()
                if equity is None:raise ValueError('Unknown target equity')
                target_times.append(time(e['execute_at']))
                targets.append({'id':eid,'execute_at':time(e['execute_at']).isoformat(),
                                'known_at':known.isoformat(),'source_sha256':e['source_sha256'],
                                'target_gross':str(sum(weights.values())),
                                'parent_id':e.get('benchmark_parent',{}).get('event_id')})
                for s in positions:
                    step=number(e['rules'][s]['step'])
                    rule=e['rules'][s]
                    if step<=0 or time(rule['known_at'])>known or not time(rule['valid_from'])<=time(e['execute_at'])<time(rule['valid_until']):
                        raise ValueError('Invalid quantity rule or rule clock')
                    target=(equity*weights[s]/marks[s]/step).to_integral_value(rounding=ROUND_FLOOR)*step if weights[s] else Decimal(0)
                    delta=target-positions[s];quantity=(abs(delta)/step).to_integral_value(rounding=ROUND_FLOOR)*step
                    if quantity:
                        oid=eid+':'+s
                        if oid in orders:raise ValueError('Duplicate order')
                        orders[oid]={'symbol':s,'side':'buy' if delta>0 else 'sell','qty':quantity,'filled':Decimal(0),
                                     'status':'open','execute':time(e['execute_at']),'expiry':time(e['expires_at']),'step':step,'rule':rule}
            elif kind=='fill':
                order=orders[e['order_id']];q=number(e['quantity']);price=number(e['price']);s=order['symbol']
                if not order['execute']<=financial<=order['expiry'] or order['status'] not in ('open','held'):raise ValueError('Invalid fill window/status')
                if q<=0 or price<=0 or q%order['step'] or q>order['qty']-order['filled'] or q>number(e['observed_capacity']):raise ValueError('Invalid fill quantity')
                rule=order['rule']
                if not time(rule['valid_from'])<=financial<time(rule['valid_until']):raise ValueError('Expired fill rules')
                if q<number(rule.get('min_qty',order['step'])) or ('max_qty' in rule and q>number(rule['max_qty'])) or q*price<number(rule.get('min_notional',0)):
                    raise ValueError('Fill violates quantity/notional bounds')
                n=q*price;commission=max(number(policy['minimum_fee']),n*number(policy['fee_bps'])/10000)
                fees+=commission
                if order['side']=='buy':cash-=n+commission;positions[s]+=q
                else:
                    if time(e['settles_at'])<financial:raise ValueError('Sale settles before execution')
                    positions[s]-=q;cash-=commission
                    if time(e['settles_at'])<=financial:cash+=n
                    else:claims[eid]={'kind':'sale','amount':n,'due_at':e['settles_at']}
                order['filled']+=q;order['status']='filled' if order['filled']==order['qty'] else 'held'
                fills.append({'id':eid,'symbol':s,'quantity':q,'side':order['side'],'execution_at':financial,'fee':commission})
            elif kind=='dividend_entitlement':
                key=e['symbol']+':'+financial.isoformat()
                if key in entitlements:raise ValueError('Duplicate economic dividend')
                entitlements[key]=eid
                if number(e['net_per_share'])<0:raise ValueError('Negative distribution')
                held=sum((f['quantity']*(1 if f['side']=='buy' else -1) for f in fills if f['symbol']==e['symbol'] and f['execution_at']<financial),Decimal(0))
                if held!=number(e['eligible_quantity']):raise ValueError('Incorrect distribution ownership')
                claims[eid]={'kind':'dividend','amount':held*number(e['net_per_share']),'due_at':None}
            elif kind=='cash_merger_entitlement':
                contract=policy['cash_merger_contract'];s=e['symbol']
                if s!=contract['symbol'] or s in retired:raise ValueError('Invalid merger identity/repeat')
                if any(o['symbol']==s and o['status'] in ('open','held') for o in orders.values()):raise ValueError('Merger has outstanding orders')
                if e['source_sha256']!=contract['completion_source_sha256'] or e['recognized_at']!=contract['recognized_at']:
                    raise ValueError('Merger source/recognition mismatch')
                if number(e['eligible_quantity'])!=positions[s] or number(e['gross_per_share'])!=number(contract['gross_per_share']):
                    raise ValueError('Merger ownership/amount mismatch')
                claims[eid]={'kind':'cash_merger_gross','amount':positions[s]*number(e['gross_per_share']),'due_at':None}
                positions[s]=Decimal(0);marks.pop(s,None)
                retired[s]={'event_id':eid,'recognized_at':e['recognized_at'],'exact_legal_effective_clock':None,'broker_payment_at':None}
            elif kind=='dividend_payment':
                claim=claims.pop(e['entitlement_id'])
                if claim['kind']!='dividend' or claim['amount']!=number(e['amount']):raise ValueError('Incorrect distribution payment')
                cash+=claim['amount']
            elif kind=='mark':curves.append({'valuation_at':financial,'equity':nav()})
            elif kind=='close_session':
                for o in orders.values():
                    if o['status'] in ('open','held'):
                        if financial<o['expiry']:raise ValueError('Premature cancellation')
                        o['status']='canceled'
            elif kind!='source_checkpoint':raise ValueError('Unknown event')
            if cash<0 or any(q<0 for q in positions.values()):raise ValueError('Borrowing/shorting in reconstruction')
        tolerance=Decimal('1e-24')
        if abs(cash-number(expected['cash']))>tolerance:raise ValueError('Cash audit mismatch')
        if any(abs(q-number(expected['positions'][s]))>tolerance for s,q in positions.items()):raise ValueError('Position audit mismatch')
        if set(claims)!=set(expected['receivables']):raise ValueError('Receivable identity mismatch')
        for key,v in claims.items():
            target=expected['receivables'][key]
            if v['kind']!=target['kind'] or v['due_at']!=target['due_at'] or abs(v['amount']-number(target['amount']))>tolerance:raise ValueError('Receivable audit mismatch')
        if set(orders)!=set(expected['orders']):raise ValueError('Order inventory mismatch')
        for oid,o in orders.items():
            other=expected['orders'][oid]
            if o['symbol']!=other['request']['symbol'] or o['side']!=other['request']['side'] or o['qty']!=number(other['request']['qty']) or o['filled']!=number(other['filled_qty']) or o['status']!=other['status']:raise ValueError('Order state audit mismatch')
        if len(fills)!=len(expected['fills']):raise ValueError('Fill inventory mismatch')
        for actual,other in zip(fills,expected['fills']):
            if actual['id']!=other['id'] or abs(actual['fee']-number(other['fee']))>tolerance:raise ValueError('Recorded fill fee mismatch')
        if entitlements!=expected['entitlements']:raise ValueError('Entitlement inventory mismatch')
        if retired!=expected['retired']:raise ValueError('Retired-security state mismatch')
        equity=nav()
        if (equity is None)!=(expected['equity'] is None) or (equity is not None and abs(equity-number(expected['equity']))>tolerance):raise ValueError('NAV audit mismatch')
        if len(curves)!=len(expected['curve']):raise ValueError('NAV curve length mismatch')
        for actual,other in zip(curves,expected['curve']):
            value=actual['equity']
            if (value is None)!=(other['equity'] is None) or (value is not None and abs(value-number(other['equity']))>tolerance):raise ValueError('NAV curve audit mismatch')
        observable=[c for c in curves if target_times and c['valuation_at']>=min(target_times)]
        complete=bool(observable) and all(c['equity'] is not None for c in observable)
        peak=number(policy['initial_cash']);drawdown=Decimal(0)
        for c in observable:
            if c['equity'] is None:continue
            peak=max(peak,c['equity']);drawdown=max(drawdown,1-c['equity']/peak)
        return {'arithmetic_audit':'PASS','unique_events':len(seen),'verified_source_files':len(source_hashes),
                'order_count':len(orders),'fill_count':len(fills),'completed_mark_observations':len(observable),
                'cash':str(cash),'equity':None if equity is None else str(equity),'total_fees':str(fees),
                'net_return':str(observable[-1]['equity']/number(policy['initial_cash'])-1) if complete else None,
                'max_close_drawdown':str(drawdown) if complete else None,
                'performance_status':'RETROSPECTIVE_GROSS_MERGER_CLAIM_SCENARIO' if complete else 'NO_COMPLETED_FORWARD_OUTCOME',
                'targets':targets,'observed_curve':[{'valuation_at':c['valuation_at'].isoformat(),
                    'equity':None if c['equity'] is None else str(c['equity'])} for c in observable],
                'comparison_policy':{k:policy.get(k) for k in ['market','currency','symbols','initial_cash','fee_bps',
                    'minimum_fee','slippage_bps','max_target_gross']},
                'formal_promotion':'NOT_PROMOTED','orders_enabled':False,
                'limits':'Not unseen OOS; gross merger claim is not spendable and excludes unknown withholding. Independent arithmetic on the same input sources; not independent market authentication or a claim of actual fills.'}

