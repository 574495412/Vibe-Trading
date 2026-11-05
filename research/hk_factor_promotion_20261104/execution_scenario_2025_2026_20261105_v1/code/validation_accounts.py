"""Advance research validation paper accounts from verified frozen captures.

Only local model orders/fills. Formal strategy admission always remains separate.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

try:
    from .market_inputs import ROOT, HK, LOADERS, checked, read, sha, schedule, valid_bar, when
    from .paper_ledger import D, digest, floor_quantity, instant
    from .paper_store import Store, immutable_json
except ImportError:
    from market_inputs import ROOT, HK, LOADERS, checked, read, sha, schedule, valid_bar, when
    from paper_ledger import D, digest, floor_quantity, instant
    from paper_store import Store, immutable_json


def settlement(market,day):
    if market=='CRYPTO':return schedule(market,day,str((pd.Timestamp(day)+pd.Timedelta(days=1)).date())).iloc[0]['open'].isoformat()
    cal=schedule(market,day,str((pd.Timestamp(day)+pd.Timedelta(days=20)).date()))
    dates=cal.index[cal.index>pd.Timestamp(day)]
    if market=='US':
        holidays=USFederalHolidayCalendar().holidays(start=day,end=dates[-1])
        dates=dates.difference(holidays);chosen=dates[0]
    else:chosen=dates[1]
    return cal.loc[chosen,'close'].isoformat()


def fee(q,price,policy):return max(D(policy['minimum_fee']),q*price*D(policy['fee_bps'])/10000)


def affordable_buys(candidates,cash,policy):
    """Scale quantities jointly using the exact max(rate, minimum) fee once."""
    def quantities(scale):
        result=[]
        for candidate in candidates:
            _,q,price,_,step,rule=candidate
            quantity=floor_quantity(q*scale,step)
            if quantity<D(rule.get('min_qty',step)) or quantity*price<D(rule.get('min_notional','0')):
                quantity=D(0)
            result.append((candidate,quantity))
        return result
    def spend(scale):
        return sum((q*c[2]+fee(q,c[2],policy) for c,q in quantities(scale) if q),D(0))
    if spend(D(1))<=cash:return quantities(D(1))
    low,high=D(0),D(1)
    for _ in range(90):
        middle=(low+high)/2
        if spend(middle)<=cash:low=middle
        else:high=middle
    result=quantities(low)
    if sum((q*c[2]+fee(q,c[2],policy) for c,q in result if q),D(0))>cash:
        raise ValueError('Buy allocation exceeds settled cash')
    return result


def account_policy(registration,account):
    return {**account,'mode':'research_validation_paper','orders_enabled':False,
            'created_at':registration['registered_at'],'max_target_gross':registration['max_target_gross'],
            'protocol_sha256':digest(registration),'economic_admission':'NOT_PROMOTED',
            'model_fills_are_venue_confirmations':False}


def hk_rules_for(bundle,processed):
    candidates=list((HK/'data').glob('venue_rules*/rules.json'))
    for p in sorted(candidates,reverse=True):
        r=read(p)
        if r['effective_date_hk']==bundle['execute_at'][:10] and when(r['observed_at'])<=when(processed):
            if sha(p.parent/'ListOfSecurities.xlsx')!=r['source']['sha256']:raise ValueError('HKEX workbook hash mismatch')
            return r
    # Rules are retrieved only at an actual decision, not on every mark/poll.
    spec=importlib.util.spec_from_file_location('hk_paper_rules',HK/'capture_rules.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    import subprocess
    dest=HK/'data'/('venue_rules_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    subprocess.run([sys.executable,str(HK/'capture_rules.py'),'--output',str(dest)],check=True,capture_output=True,timeout=45)
    r=read(dest/'rules.json')
    if r['effective_date_hk']!=bundle['execute_at'][:10]:raise ValueError('HKEX rules not labeled for next execution session')
    return r


def target_rules(bundle,account,now,hk_rules=None):
    until=(when(bundle['expires_at'])+pd.Timedelta(seconds=1)).isoformat()
    common={'known_at':bundle['known_at'],'valid_from':bundle['known_at'],'valid_until':until,
            'rule_status':'CURRENT_OBSERVATION_CARRIED_TO_NEXT_MODEL_EXECUTION_NOT_HISTORICAL_CERTIFICATION'}
    if account['market']=='HK':
        if hk_rules is None:raise ValueError('Current HKEX rules required')
        if when(hk_rules['observed_at'])>when(now):raise ValueError('Future HKEX rules')
        if hk_rules['effective_date_hk']!=bundle['execute_at'][:10]:raise ValueError('Wrong effective HK rules day')
        by={r['symbol']:r for r in hk_rules['symbols']}
        return {s:{**common,'known_at':hk_rules['observed_at'],'step':str(by[s]['board_lot']),
                   'min_qty':str(by[s]['board_lot']),'min_notional':'0','source_sha256':hk_rules['source']['sha256']} for s in account['symbols']}
    return {s:{**common,**(bundle['rules'][s] if account['market']=='CRYPTO' else {'step':'1','min_qty':'1','min_notional':'0'})} for s in account['symbols']}


def target_due(ledger,bundle,account):
    previous=[e for e in ledger.events if e['kind']=='target']
    if not bundle['forecast_sealed']:return False
    if account['market']=='US' and not previous:return True
    if account['market']=='CRYPTO':return True
    return bundle['monthend'] and not any(e.get('decision_session')==bundle['day'] for e in previous)


def build_plan(ledger,bundle,account,now,hk_rules=None,*,allow_targets=True):
    """Plan a whole source-consumption transaction before publishing any events."""
    if when(bundle['known_at'])<when(ledger.policy['created_at']):return [],'WAITING_POST_REGISTRATION_CAPTURE'
    if when(bundle['known_at'])>when(now):raise ValueError('Capture from the future')
    marker='source:'+bundle['source_sha256']+':done'
    if marker in ledger.seen:return [],'ALREADY_CONSUMED'
    working=copy.deepcopy(ledger);events=[];market=account['market'];symbols=account['symbols']
    def add(kind,suffix,**fields):
        event={'id':bundle['source_sha256']+':'+suffix,'kind':kind,'known_at':now,
               'source_sha256':bundle['source_sha256'],'source_path':bundle['path'],**fields}
        if kind=='source_checkpoint':event['id']=marker
        working.apply(event);events.append(event)
    cal=schedule(market,str(when(ledger.policy['created_at']).date()),str((pd.Timestamp(bundle['day'])+pd.Timedelta(days=1)).date()))
    for date,row in cal.iterrows():
        day=str(date.date());close=row['close'];opened=row['open']
        if close<=when(working.last_financial_at):continue
        bars={s:bundle['bars'].get(s,{}).get(day) for s in symbols}
        active={o.request.symbol for o in working.book.open_orders() if when(working.schedules[o.order_id]['execute_at'])==opened}
        needed={s for s,q in working.positions.items() if q}|active
        if any(not bars[s] or not valid_bar(bars[s]) for s in needed):
            raise ValueError(f'Missing/invalid held or execution bar: {day}')
        # Events are replayed in economic order even though the source arrives later.
        for s in symbols:
            acts=[a for a in bundle['actions'].get(s,[]) if a['date']==day]
            if any(a['kind']!='dividends' for a in acts) and (working.positions[s] or s in active):
                raise ValueError(f'Unsupported corporate action for {s} on {day}')
            amounts=[D(a['amount']) for a in acts if a['kind']=='dividends']
            if amounts and working.positions[s]:
                net=sum(amounts)*(D('.7') if market=='US' else D('1'))
                add('dividend_entitlement','dividend:'+day+':'+s,symbol=s,entitlement_at=opened.isoformat(),
                    eligible_quantity=str(working.positions[s]),net_per_share=str(net))
        orders=sorted([o for o in working.book.open_orders() if when(working.schedules[o.order_id]['execute_at'])==opened],
                      key=lambda o:(o.request.side=='buy',o.request.symbol))
        previous_cal=schedule(market,str((date-pd.Timedelta(days=15)).date()),day)
        previous=str(previous_cal.index[-1].date())
        candidates=[]
        for order in orders:
            s=order.request.symbol;prior=bundle['bars'].get(s,{}).get(previous)
            if not prior or not valid_bar(prior):raise ValueError('Previous volume capacity is unavailable')
            rule=working.schedules[order.order_id]['rule'];step=D(rule['step'])
            capacity=floor_quantity(D(prior['volume'])*D('.001'),step)
            qty=min(order.request.qty-order.filled_qty,capacity,D(rule.get('max_qty',str(order.request.qty))))
            qty=floor_quantity(qty,step)
            price=D(bars[s]['open'])*(1+(1 if order.request.side=='buy' else -1)*D(account['slippage_bps'])/10000)
            candidates.append((order,qty,price,capacity,step,rule))
        buys=[c for c in candidates if c[0].request.side=='buy' and c[1]>0]
        def execute(c,qty):
            order,_,price,capacity,step,rule=c
            if qty<=0 or qty<D(rule.get('min_qty',step)) or qty*price<D(rule.get('min_notional','0')):return
            add('fill','fill:'+day+':'+order.order_id,order_id=order.order_id,execution_at=opened.isoformat(),
                settles_at=settlement(market,day),quantity=str(qty),price=str(price),observed_capacity=str(capacity),
                reference_open=str(bars[order.request.symbol]['open']),fill_model='PRECOMMITTED_NEXT_OPEN_PROXY_NOT_ACTUAL_FILL')
        for c in candidates:
            if c[0].request.side=='sell':execute(c,min(c[1],working.positions[c[0].request.symbol]))
        for c,quantity in affordable_buys(buys,working.cash,account):
            execute(c,quantity)
        marks={s:str(bars[s]['close']) if bars[s] and valid_bar(bars[s]) else None for s in symbols}
        add('mark','mark:'+day,valuation_at=close.isoformat(),marks=marks)
        if working.book.open_orders() and all(when(working.schedules[o.order_id]['expires_at'])<=close for o in working.book.open_orders()):
            add('close_session','expire:'+day,session_close_at=close.isoformat())
    if allow_targets and target_due(working,bundle,account):
        if when(bundle['execute_at'])<=when(now):raise ValueError('Missed prospective order-sealing window; no backfill')
        if market=='CRYPTO':
            deadline=when(read(bundle['path'])['forecast_deadline_utc'])
            if when(now)>deadline:raise ValueError('Missed crypto quantity-freeze deadline')
        marks={s:str(bundle['bars'][s][bundle['day']]['close']) if valid_bar(bundle['bars'].get(s,{}).get(bundle['day'],{})) else None for s in symbols}
        weights={s:str(bundle['weights'].get(s,'0')) for s in symbols}
        add('target','target:'+bundle['day'],decision_session=bundle['day'],signal_at=bundle['close_at'],
            execute_at=bundle['execute_at'],expires_at=bundle['expires_at'],weights=weights,marks=marks,
            rules=target_rules(bundle,account,now,hk_rules))
    add('source_checkpoint','done',source_capture_known_at=bundle['known_at'])
    return events,'RESEARCH_VALIDATION_ACTIVE'


def process(account,registration,root):
    directory=root/account['id'];policy=account_policy(registration,account)
    policy_path=directory/'policy.json'
    created=read(policy_path)['created_at'] if policy_path.exists() else datetime.now(timezone.utc).isoformat()
    policy.update(created_at=created,registered_at=registration['registered_at'])
    with Store(directory,policy) as store:
        bundle=LOADERS[account['market']]()
        hk_rules=hk_rules_for(bundle,datetime.now(timezone.utc).isoformat()) if account['market']=='HK' and target_due(store.ledger,bundle,account) else None
        now=datetime.now(timezone.utc).isoformat()
        events,status=build_plan(store.ledger,bundle,account,now,hk_rules)
        snapshot=store.apply_many(events)
        result={'checked_at':now,'account':account['id'],'status':status,'source':bundle['path'],
                'formal_promotion':'NOT_PROMOTED','orders_enabled':False,'simulated_order_count':len(snapshot['orders']),
                'simulated_fill_count':len(snapshot['fills']),'snapshot':snapshot}
        temporary=directory/'latest.tmp';temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(directory/'latest.json')
        return {k:v for k,v in result.items() if k!='snapshot'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT/'runtime/validation_accounts')
    args=parser.parse_args();registration=read(ROOT/'validation_policy_v1.json');results=[]
    for account in registration['accounts']:
        try:results.append(process(account,registration,args.root))
        except Exception as error:
            results.append({'account':account['id'],'status':'INPUT_OR_ACCOUNT_ERROR','error':f'{type(error).__name__}: {error}',
                            'formal_promotion':'NOT_PROMOTED','orders_enabled':False})
    status={'generated_at':datetime.now(timezone.utc).isoformat(),'accounts':results,'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    args.root.mkdir(parents=True,exist_ok=True);temp=args.root/'status.tmp';temp.write_text(json.dumps(status,indent=2)+'\n');temp.replace(args.root/'status.json')
    print(json.dumps(status,indent=2))
    return 2 if any(r['status']=='INPUT_OR_ACCOUNT_ERROR' for r in results) else 0


if __name__=='__main__':raise SystemExit(main())
