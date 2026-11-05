"""Explain unfilled small orders and residual exposure in the saved scenario."""
import argparse
from collections import Counter
from datetime import datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path


def D(x):return Decimal(str(x))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main(root):
    root=root.resolve();reg=json.loads((root/'registration.json').read_text())
    decisions=json.loads((root/'decisions.json').read_text());reports=[]
    for name in reg['strategies']:
        file=root/name/'events_and_snapshot.json';record=json.loads(file.read_text());s=record['snapshot']
        curves=json.loads((root/name/'daily_curve.json').read_text());curve={r['date']:r for r in curves}
        canceled=[]
        for oid,order in s['orders'].items():
            if order['status']!='canceled':continue
            schedule=s['schedules'][oid];day=schedule['execute_at'][:10];request=order['request'];symbol=request['symbol']
            source=root/'sources'/(day+'.json');bundle=json.loads(source.read_text());raw=D(bundle['bars'][symbol][day]['open'])
            price=raw*(1+D(s['policy']['slippage_bps'])/10000*(1 if request['side']=='buy' else -1))
            q=D(request['qty']);notional=q*price;rule=schedule['rule']
            if D(order['filled_qty']) or q<D(rule['min_qty']) or q%D(rule['step']) or notional>=D(rule['min_notional']):
                raise ValueError('Canceled order needs a different reason; do not label every cancellation as minimum notional')
            canceled.append({'order_id':oid,'date':day,'symbol':symbol,'side':request['side'],'quantity':str(q),
                             'model_execution_notional_usdt':str(notional),'minimum_notional_usdt':rule['min_notional'],
                             'reason':'BELOW_MIN_NOTIONAL_AT_MODELED_EXECUTION_PRICE','source_sha256':sha(source)})
        zero_targets=[]
        if name!='fixed_80_equal_weight':
            for r in decisions:
                if any(D(v)>0 for v in r['weights'].values()):continue
                execute=(datetime.fromisoformat(r['reference_day'])+timedelta(days=3)).date().isoformat();row=curve[execute]
                zero_targets.append({'decision_reference_day':r['reference_day'],'execution_day':execute,
                                     'residual_market_value_usdt':row['market_value'],'residual_gross':row['gross_exposure'],'positions':row['positions']})
        reports.append({'strategy':name,'saved_events_sha256':sha(file),'canceled_orders':canceled,
                        'canceled_order_count':len(canceled),'cancel_reasons':{'below_minimum_notional':len(canceled)},
                        'zero_target_executions':zero_targets,
                        'nonzero_residual_after_zero_target_count':sum(D(r['residual_market_value_usdt'])>0 for r in zero_targets),
                        'max_zero_target_residual_market_value_usdt':str(max([D(0)]+[D(r['residual_market_value_usdt']) for r in zero_targets]))})
    result={'generated_at_utc':datetime.now(timezone.utc).isoformat(),'diagnostic_sha256':sha(__file__),
            'positive_assets_per_monday':dict(Counter(sum(D(v)>0 for v in r['weights'].values()) for r in decisions)),
            'accounts':reports,'meaning':'Retrospective minimum-notional proxy uses execution price, not authenticated venue rolling average filter price. Small orders expire; leftover positions remain valued, not silently cleared.',
            'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    with (root/'execution_diagnostics.json').open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps([{k:v for k,v in r.items() if k not in ['canceled_orders','zero_target_executions','saved_events_sha256']} for r in reports],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execution',type=Path,required=True)
    main(parser.parse_args().execution)
