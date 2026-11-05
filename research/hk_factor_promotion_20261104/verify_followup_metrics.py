"""Recompute follow-up returns/drawdowns from independently audited daily NAVs."""
from decimal import Decimal
import json
from pathlib import Path
import sys


def verify(root):
    root=Path(root);registration=json.loads((root/'registration.json').read_text())
    windows={'2026_all':registration['window'],**registration['calendar_segments']};accounts=[]
    for path in sorted(root.glob('*bps.json')):
        account=json.loads(path.read_text());curve=account['curve'];checks={}
        for label,(start,end) in windows.items():
            rows=[r for r in curve if start<=r['date']<end]
            earlier=[r for r in curve if r['date']<start]
            initial=Decimal(str(earlier[-1]['net_liquidation_nav'])) if earlier else Decimal('100000')
            peak=initial;dd=Decimal(0)
            for row in rows:
                v=Decimal(str(row['net_liquidation_nav']));peak=max(peak,v);dd=max(dd,1-v/peak)
            ret=Decimal(str(rows[-1]['net_liquidation_nav']))/initial-1
            metric=account['metrics'][label]
            for name,value in [('net_return',ret),('max_close_drawdown',dd)]:
                if abs(value-Decimal(str(metric[name])))>Decimal('1e-12'):raise ValueError((path,label,name,'metric mismatch'))
            if len(rows)!=metric['sessions']:raise ValueError('Session count mismatch')
            checks[label]={'net_return':str(ret),'max_close_drawdown':str(dd),'sessions':len(rows)}
        compounded=Decimal(1)
        for key in registration['calendar_segments']:compounded*=1+Decimal(checks[key]['net_return'])
        if abs(compounded-1-Decimal(checks['2026_all']['net_return']))>Decimal('1e-24'):raise ValueError('Segments do not reconcile')
        accounts.append({'account':path.stem,'checks':checks,'consistent':True})
    report={'accounts':accounts,'all_consistent':len(accounts)==10,'scope':'Independent Decimal metrics on same audited daily net-liquidation NAVs; not market-source or economic qualification.'}
    target=root/'metric_audit.json'
    with target.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    return report


if __name__=='__main__':
    r=verify(sys.argv[1]);print(json.dumps({'accounts':len(r['accounts']),'all_consistent':r['all_consistent']}))
