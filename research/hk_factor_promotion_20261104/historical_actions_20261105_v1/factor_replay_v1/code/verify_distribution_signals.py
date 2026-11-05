"""Independent scalar/Decimal verification; imports no production factor or replay.

Same-source arithmetic and causal-window check, not exchange certification.
"""
from __future__ import annotations
import ast
import csv
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

import exchange_calendars as xcals


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open() as stream:
        rows=list(csv.DictReader(stream))
    for row in rows:
        if 'date' not in row and '' in row:
            row['date']=row.pop('')  # pandas calendar index has no header name
    if len({r['date'] for r in rows})!=len(rows):raise ValueError('Duplicate date')
    return {r['date']:r for r in rows}


def verify(root):
    root=Path(root).resolve();parent=root.parent
    registration=json.loads((root/'signal_registration.json').read_text())
    for path,digest in registration['files'].items():
        if sha(path)!=digest:raise ValueError('Registered input changed: '+path)
    p=json.loads((parent/'protocol.json').read_text())
    saved=read_csv(root/'derived/0700_signal_index.csv')
    calendar_path=next(Path(s) for s in registration['files'] if s.endswith('/equities/data.py'))
    tree=ast.parse(calendar_path.read_text())
    closures=next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HK_CLOSURES' for t in node.targets))
    sessions=xcals.get_calendar('XHKG',start='2016-01-01',end='2026-11-05').sessions
    days=[str(d.date()) for d in sessions if '2016-01-01'<=str(d.date())<'2026-11-05' and str(d.date()) not in closures]
    if days!=list(saved):raise ValueError('Calendar mismatch')
    actions=json.loads((root/'actions.json').read_text());extra={};boundary=[]
    for action in actions:
        child,day=action['child_symbol'],action['ex_date']
        raw=json.loads((root/'raw'/f'{child}_tencent_{day[:4]}.json').read_text())
        sec='hk'+child[:-3].zfill(5)
        row=next(x for x in raw['data'][sec]['day'] if x[0]==day)
        close=Decimal(row[2]);value=close*Decimal(action['ratio_numerator'])/Decimal(action['ratio_denominator'])
        if abs(value-Decimal(str(action['gross_noncash_value_per_parent_share_hkd'])))>Decimal('1e-12'):raise ValueError('Action value mismatch')
        if day in extra:raise ValueError('Duplicate action')
        extra[day]=value
        # Cross-check the close in the separate raw Yahoo response.
        y=json.loads((root/'raw'/f'{child}_yahoo.json').read_text())['chart']['result'][0]
        at=next(i for i,t in enumerate(y['timestamp']) if datetime.fromtimestamp(t,timezone.utc).date().isoformat()==day)
        delta=abs(close-Decimal(str(y['indicators']['quote'][0]['close'][at])))
        if delta>Decimal('.001'):raise ValueError('Conflicting child raw close')
        boundary.append({'child':child,'ex_date':day,'gross_noncash_per_parent_share_hkd':str(value),'yahoo_close_difference_hkd':str(delta)})
    series={};maximum_index_error=0.
    with localcontext() as context:
        context.prec=50
        for symbol in p['members']:
            prices=read_csv(parent/'data/tencent_20261104'/(symbol+'.csv'))
            dividends=read_csv(parent/'data/capture_20261104_v2'/(symbol+'.csv'))
            for repaired in [False,True]:
                values=[];previous=None;level=Decimal(100)
                for day in days:
                    q=prices.get(day);d=dividends.get(day)
                    valid=q is not None and d is not None
                    if valid:
                        raw=[q.get(k,'') for k in ['open','high','low','close','volume']]+[d.get('dividend',''),d.get('split','')]
                        valid=all(v and math.isfinite(float(v)) for v in raw)
                        if valid:
                            o,h,l,c,v=map(Decimal,raw[:5]);cashdiv,split=map(Decimal,raw[5:])
                            valid=min(o,h,l,c,v)>0 and h>=max(o,l,c) and l<=min(o,h,c)
                            if split!=1:raise ValueError('Unsupported split')
                    if not valid:values.append(None);previous=None;continue
                    add=extra.get(day,Decimal(0)) if repaired and symbol=='0700.HK' else Decimal(0)
                    level=Decimal(100) if previous is None else level*(c+cashdiv+add)/previous
                    values.append(float(level));previous=c
                    if symbol=='0700.HK':
                        field='corrected_index' if repaired else 'old_index'
                        error=abs(float(level)-float(saved[day][field]));maximum_index_error=max(maximum_index_error,error)
                        if error>1e-8:raise ValueError('Parent index mismatch')
                series[symbol,repaired]=values
    reports=json.loads((root/'monthly_signal_comparison.json').read_text())
    expected_months=[days[i] for i in range(len(days)-1) if days[i][:7]!=days[i+1][:7] and days[i]>='2018-12-31']
    if len(reports)!=3*len(expected_months):raise ValueError('Missing decisions')
    counts={};max_score_error=0.;checked=0
    for report in reports:
        day,name=report['date'],report['factor'];i=days.index(day)
        counts.setdefault(name,[]).append(day)
        for repaired,label in [(False,'old'),(True,'corrected')]:
            raw={};unknown=False
            window=253 if 'momentum' in name else 64
            for symbol in p['members']:
                xs=series[symbol,repaired][i-window+1:i+1]
                if len(xs)!=window or any(v is None for v in xs):unknown=True;break
                returns=[b/a-1 for a,b in zip(xs,xs[1:])]
                sigma=statistics.stdev(returns[-63:])
                if 'low_volatility' in name:value=-sigma
                elif 'momentum' in name:value=(xs[-22]/xs[0]-1)/sigma
                else:value=(xs[-1]/xs[-64]-1)/sum(abs(r) for r in returns[-63:])
                raw[symbol]=value
            if unknown:
                if report[label+'_weights'] is not None or any(v is not None for v in report[label+'_scores'].values()):raise ValueError('Unknown signal fabricated')
                continue
            mean,stdev=statistics.mean(raw.values()),statistics.stdev(raw.values())
            scores={s:(v-mean)/stdev for s,v in raw.items()}
            for s,value in scores.items():
                err=abs(value-report[label+'_scores'][s]);max_score_error=max(max_score_error,err);checked+=1
                if err>1e-8:raise ValueError(('Independent factor mismatch',name,day,s,err))
            selected=sorted(scores,key=lambda s:(-scores[s],s))[:p['top_n']]
            weights={s:p['gross_target']/len(selected) for s in selected}
            if weights!=report[label+'_weights']:raise ValueError('Selection mismatch')
        if report['weights_changed']!=(report['old_weights']!=report['corrected_weights']):raise ValueError('Change flag mismatch')
    if any(d!=expected_months for d in counts.values()) or len(counts)!=3:raise ValueError('Decision coverage/order mismatch')
    summary=json.loads((root/'signal_summary.json').read_text())
    for name in counts:
        rows=[r for r in reports if r['factor']==name]
        target=summary['factors'][name]
        if target['weights_changed_dates']!=[r['date'] for r in rows if r['weights_changed']]:raise ValueError('Summary mismatch')
    proxies=json.loads((root/'frozen_inventory_value_proxies.json').read_text())
    for row in proxies:
        acct=json.loads((parent/'results_v2'/(row['account']+'.json')).read_text())
        q=sum((Decimal(str(f['quantity']))*(1 if f['side']=='BUY' else -1) for f in acct['fills'] if f['symbol']=='0700.HK' and f['date']<row['ex_date']),Decimal(0))
        if q!=Decimal(row['frozen_parent_shares']):raise ValueError('Inventory mismatch')
        if abs(q*extra[row['ex_date']]-Decimal(row['fractional_gross_market_value_proxy_hkd']))>Decimal('1e-10'):raise ValueError('Gross inventory proxy mismatch')
        if row['actual_cash_payment_hkd'] is not None or row['actual_delivered_whole_child_shares'] is not None:raise ValueError('Invented payment')
    return {'verified_at_utc':datetime.now(timezone.utc).isoformat(),'verifier_sha256':sha(__file__),
            'registered_source_files':len(registration['files']),'calendar_sessions':len(days),
            'monthly_decisions':len(reports),'factor_cells_checked':checked,'max_absolute_zscore_error':max_score_error,
            'max_parent_index_error':maximum_index_error,'inventory_proxies_checked':len(proxies),
            'boundary_checks':boundary,'all_consistent':True,
            'scope':'Independent scalar formulas, Decimal indices/inventory, direct raw child close and shared exchange-calendar package. Same-source arithmetic, not external market certification or repaired account NAV.'}


if __name__=='__main__':
    root=Path(sys.argv[1]);result=verify(root)
    with (root/'signal_verification.json').open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['boundary_checks','scope']}))
