"""Independent saved crypto-source, target, fill, cash and curve reconstruction.

Decimal calculations below do not call the production planner or factor. A
separate final Ledger.restore checks the persisted native hash-chain replay.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime,timedelta,timezone
from decimal import Decimal,ROUND_FLOOR,localcontext
import hashlib
import io
import json
from pathlib import Path
import zipfile

from research.cross_market_promotion_20261104.independent_audit import reconstruct
from research.cross_market_promotion_20261104.paper_ledger import Ledger


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def D(v):return Decimal(str(v))
def when(s):return datetime.fromisoformat(s.replace('Z','+00:00'))
def close_enough(a,b):
    if abs(D(a)-D(b))>D('1e-20'):raise ValueError(('Decimal mismatch',str(a),str(b)))


def verify_sources(root):
    quality=json.loads((root/'data_quality.json').read_text());bars={};checked=0
    for spec in quality['symbols']:
        symbol=spec['symbol'];path=root/'derived'/(symbol+'.csv')
        if sha(path)!=spec['csv_sha256']:raise ValueError('Changed normalized source')
        with path.open() as stream:rows=list(csv.DictReader(stream))
        by={r['date']:r for r in rows};bars[symbol]=by
        if len(by)!=700 or len(rows)!=700:raise ValueError('Incomplete source grid')
        prior=None
        for r in rows:
            day=when(r['date']+'T00:00:00+00:00')
            if prior is not None and day-prior!=timedelta(days=1):raise ValueError('Gap in daily source')
            prior=day
        for path in sorted((root/'raw').glob(symbol+'-1d-*.zip')):
            expected=(root/'raw'/(path.name+'.CHECKSUM')).read_text().split()
            if expected[0]!=sha(path) or expected[1].lstrip('*')!=path.name:raise ValueError('Official CHECKSUM mismatch')
            with zipfile.ZipFile(path) as z:
                if z.namelist()!=[path.stem+'.csv']:raise ValueError('ZIP member mismatch')
                raw=list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode())))
            for row in raw:
                scale=1_000_000 if int(row[0])>=10**15 else 1000
                day=datetime.fromtimestamp(int(row[0])//scale,timezone.utc)
                normalized=by[day.date().isoformat()]
                if int(row[0])!=int(day.timestamp())*scale or day.hour or day.minute or day.second:raise ValueError('Not UTC midnight')
                if int(row[6])!=int(row[0])+86400*scale-1:raise ValueError('Invalid archive day-end')
                for key,i in [('open',1),('high',2),('low',3),('close',4),('volume',5),('quote_volume',7),('trades',8)]:
                    if D(row[i])!=D(normalized[key]):raise ValueError('ZIP/table numeric mismatch')
                    checked+=1
                if int(normalized['source_open_time'])!=int(row[0]) or int(normalized['source_close_time'])!=int(row[6]):raise ValueError('Timestamp changed in normalization')
    return bars,checked


def verify_account(folder,bars,registration,decision_rows):
    saved=json.loads((folder/'events_and_snapshot.json').read_text());events,snapshot=saved['events'],saved['snapshot'];policy=snapshot['policy']
    independent=reconstruct(policy,events,snapshot)
    with (folder/'daily_curve.json').open() as stream:curve=json.load(stream)
    summary=json.loads((folder/'summary.json').read_text());name=summary['strategy'];rows={r['date']:r for r in curve}
    decisions={r['reference_day']:r for r in decision_rows};cash=D(policy['initial_cash']);positions={s:D(0) for s in policy['symbols']}
    fees=D(0);slippage=D(0);fills=0;marks=0;targets=[]
    with localcontext() as ctx:
        ctx.prec=60
        for event in events:
            kind=event['kind']
            if kind=='target':
                day=event['decision_session'];decision=decisions[day];reference=when(day+'T00:00:00+00:00')
                formation=reference+timedelta(days=1);execution=formation+timedelta(days=2)
                if formation.weekday()!=0 or when(event['known_at'])!=formation+timedelta(minutes=5,seconds=30):raise ValueError('Not fixed Monday formation')
                if when(event['execute_at'])!=execution or when(event['expires_at'])!=execution+timedelta(days=1,milliseconds=-1):raise ValueError('Execution delay changed')
                desired={s:D('.4') if D(decision['scores'][s])>0 else D(0) for s in positions};gross=sum(desired.values())
                if name=='matched_target_gross_equal_weight':desired={s:gross/2 for s in positions}
                elif name=='fixed_80_equal_weight':desired={s:D('.4') for s in positions}
                elif name!='spot_trend_28d':raise ValueError('Unregistered strategy')
                if {s:D(v) for s,v in event['weights'].items()}!=desired:raise ValueError('Rule or control weight mismatch')
                for s in positions:
                    if D(event['marks'][s])!=D(bars[s][day]['close']):raise ValueError('Target mark uses wrong source')
                    for k,v in registration['rules'][s].items():
                        if D(event['rules'][s][k])!=D(v):raise ValueError('Filter assumption changed')
                targets.append(event)
            elif kind=='fill':
                order=snapshot['orders'][event['order_id']]['request'];s,side=order['symbol'],order['side'];date=when(event['execution_at']);day=date.date().isoformat()
                if date.weekday()!=2 or date.time().isoformat()!='00:00:00':raise ValueError('Not Wednesday open')
                q,price=D(event['quantity']),D(event['price']);raw=D(bars[s][day]['open']);rate=D(policy['slippage_bps'])/10000
                close_enough(price,raw*(1+rate if side=='buy' else 1-rate))
                if D(event['reference_open'])!=raw or when(event['settles_at'])!=date:raise ValueError('Source/instant-settlement mismatch')
                rule=snapshot['schedules'][event['order_id']]['rule'];step=D(rule['step']);prior=(date-timedelta(days=1)).date().isoformat()
                cap=(D(bars[s][prior]['volume'])*D('.001')/step).to_integral_value(rounding=ROUND_FLOOR)*step
                if D(event['observed_capacity'])!=cap or q>cap or q>D(rule['max_qty']) or q<D(rule['min_qty']) or q%step or q*price<D(rule['min_notional']):raise ValueError('Quantity/notional/capacity violation')
                paid=max(D(policy['minimum_fee']),q*price*D(policy['fee_bps'])/10000)
                if side=='buy':cash-=q*price+paid;positions[s]+=q
                elif side=='sell':cash+=q*price-paid;positions[s]-=q
                else:raise ValueError('Unknown side')
                if cash<0 or any(q<0 for q in positions.values()):raise ValueError('Borrowed cash or short position')
                fees+=paid;slippage+=q*raw*rate;fills+=1
            elif kind=='mark':
                day=event['valuation_at'][:10];row=rows[day];marks+=1
                if any(D(event['marks'][s])!=D(bars[s][day]['close']) for s in positions):raise ValueError('Wrong close mark')
                value=sum((q*D(bars[s][day]['close']) for s,q in positions.items()),D(0));nav=cash+value;exit_fee=value*D(policy['fee_bps'])/10000
                for k,v in [('cash',cash),('market_value',value),('nav',nav),('exit_fee_reserve',exit_fee),('nav_less_exit_fees',nav-exit_fee),('gross_exposure',value/nav)]:close_enough(row[k],v)
                for s,q in positions.items():close_enough(row['positions'][s],q)
            elif kind not in ['source_checkpoint','close_session']:raise ValueError('Unexpected financial event')
        if marks!=669 or fills!=summary['fills'] or len(targets)!=len(decisions) or len(targets)!=summary['targets']:raise ValueError('Incomplete account path')
        close_enough(fees,summary['total_model_fees_usdt']);close_enough(cash,snapshot['cash'])
        for s,q in positions.items():close_enough(q,snapshot['positions'][s])
        for label,start,end in [('all','2025-01-01','2026-11-01'),('2025','2025-01-01','2026-01-01'),('2026_ytd','2026-01-01','2026-11-01')]:
            selected=[r for r in curve if start<=r['date']<end];previous=[r for r in curve if r['date']<start]
            base=D(previous[-1]['nav_less_exit_fees']) if previous else D(policy['initial_cash']);peak=base;dd=D(0)
            for row in selected:
                value=D(row['nav_less_exit_fees']);peak=max(peak,value);dd=max(dd,(peak-value)/peak)
            close_enough(summary['windows'][label]['net_return'],D(selected[-1]['nav_less_exit_fees'])/base-1)
            close_enough(summary['windows'][label]['max_close_drawdown'],dd)
    print(json.dumps({'strategy':name,'source_fill_curve_audit':'PASS','restoring_events':len(events)}),flush=True)
    Ledger.restore(policy,events,snapshot)
    return {'strategy':name,'events_restored':len(events),'source_fill_checks':fills,'daily_curve_checks':marks,'targets_checked':len(targets),
            'independent_arithmetic':independent['arithmetic_audit'],'slippage_usdt':str(slippage),'fees_usdt':str(fees),
            'saved_events_sha256':sha(folder/'events_and_snapshot.json'),'saved_curve_sha256':sha(folder/'daily_curve.json'),
            'saved_summary_sha256':sha(folder/'summary.json'),'all_consistent':True},targets


def main(root):
    root=root.resolve();out=root/'execution';reg=json.loads((out/'registration.json').read_text())
    frozen={p:sha(p) for p in [Path(__file__)]}
    for path,digest in reg['sources'].items():
        if sha(path)!=digest:raise ValueError('Registered source changed')
    bars,cells=verify_sources(root);decisions=json.loads((out/'decisions.json').read_text())
    for row in decisions:
        for s in bars:
            score=D(bars[s][row['reference_day']]['close'])/D(bars[s][row['lookback_day']]['close'])-1
            if (when(row['reference_day']+'T00:00:00+00:00')-when(row['lookback_day']+'T00:00:00+00:00')).days!=28:raise ValueError('Wrong lookback')
            close_enough(row['scores'][s],score)
            if D(row['weights'][s])!=(D('.4') if score>0 else 0):raise ValueError('Score/weight mismatch')
    reports=[];targets=[]
    for name in reg['strategies']:
        report,rows=verify_account(out/name,bars,reg,decisions);reports.append(report);targets.append(rows)
    for group in zip(*targets):
        for other in group[1:]:
            if any(group[0][k]!=other[k] for k in ['decision_session','signal_at','execute_at','expires_at','marks','rules','source_path','source_sha256']):raise ValueError('Unpaired benchmark assumption')
        if sum(map(D,group[0]['weights'].values()))!=sum(map(D,group[1]['weights'].values())):raise ValueError('Gross not matched')
    for path,digest in {**reg['sources'],**{str(k):v for k,v in frozen.items()}}.items():
        if sha(path)!=digest:raise ValueError('Source/verifier changed during verification')
    result={'verified_at_utc':datetime.now(timezone.utc).isoformat(),'verifier_sha256':sha(__file__),
            'source_numeric_cells_checked':cells,'registered_sources':len(reg['sources']),'decision_scores_checked':len(decisions)*2,
            'paired_targets':len(decisions),'accounts':reports,'all_consistent':True,'orders_enabled':False,'promotion':'NOT_PROMOTED',
            'scope':'Independent raw ZIP, clock, Decimal factor, targets, fills, cash, positions, daily NAV, fees, metrics and fresh-process full native replay. Same exchange data and counterfactual current filters; not prospective qualification.'}
    with (out/'persisted_verification.json').open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({'accounts':len(reports),'source_cells':cells,'paired_targets':len(decisions),'all_consistent':True}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path,required=True)
    main(parser.parse_args().source)
