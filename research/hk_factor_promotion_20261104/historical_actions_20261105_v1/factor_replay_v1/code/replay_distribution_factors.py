"""Reprice all original HK factors using verified distribution-aware signals.

Limited to the original fractional diagnostic. Fails if any replay carries a
material Tencent position into either distribution, because delivery/cash/odd-lot
accounting has not been certified. The exposed equal-weight account is excluded.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import shutil

import pandas as pd
import audit
import run

ROOT=Path(__file__).resolve().parent


def metrics_check(account,p):
    checks={}
    for label,(start,end) in {'all':p['historical_account'],'train':p['train'],'validation':p['validation'],'oos':p['retrospective_oos']}.items():
        rows=[r for r in account['curve'] if start<=r['date']<end]
        prior=[r for r in account['curve'] if r['date']<start]
        initial=Decimal(str(prior[-1]['net_liquidation_nav'])) if prior else Decimal(str(p['initial_cash_hkd']))
        peak=initial;dd=Decimal(0)
        for row in rows:
            value=Decimal(str(row['net_liquidation_nav']));peak=max(peak,value);dd=max(dd,1-value/peak)
        ret=Decimal(str(rows[-1]['net_liquidation_nav']))/initial-1
        for key,val in [('net_return',ret),('max_close_drawdown',dd)]:
            if abs(val-Decimal(str(account['metrics'][label][key])))>Decimal('1e-12'):raise ValueError('Metric mismatch')
        if len(rows)!=account['metrics'][label]['sessions']:raise ValueError('Session count mismatch')
        checks[label]={'net_return':str(ret),'max_close_drawdown':str(dd),'sessions':len(rows)}
    return checks


def main(source,output):
    source,output=source.resolve(),output.resolve()
    oldreg=json.loads((source/'signal_registration.json').read_text())
    verification=json.loads((source/'signal_verification.json').read_text())
    if not verification['all_consistent']:raise ValueError('Signal audit did not pass')
    for path,digest in oldreg['files'].items():
        if run.sha(path)!=digest:raise ValueError('Changed signal input')
    output.mkdir(parents=True,exist_ok=False)
    files=[Path(__file__),ROOT/'audit.py',ROOT/'verify_distribution_signals.py',source/'signal_verification.json',
           source/'monthly_signal_comparison.json',source/'derived/0700_signal_index.csv',source/'actions.json']
    bindings={**oldreg['files'],**{str(p):run.sha(p) for p in files}}
    code=output/'code';code.mkdir()
    for path in [Path(__file__),ROOT/'audit.py',ROOT/'verify_distribution_signals.py',ROOT/'distribution_signal_audit.py',ROOT/'run.py']:
        shutil.copy2(path,code/path.name)
    run.write(output/'registration.json',{
        'registered_at_utc':datetime.now(timezone.utc).isoformat(),'files':bindings,
        'scope':'All three original factors at both original costs, same 2019-2025 fractional account. Known-data signal repair; retrospective, not independent forward OOS.',
        'inclusion_rule':'All factor accounts, without return-based selection. Reject if corrected replay carries >1e-10 Tencent shares into either known distribution.',
        'excluded':'Same-cohort equal weight holds Tencent at both boundaries; do not recompute or use its uncorrected relative return. No replacement benchmark selected.',
        'unchanged':['cohort','three factors','lookbacks','top_n','gross target','costs','dates','nominal execution opens','fractional model'],
        'limits':['No historical board-lot execution certification','No T+2 cash settlement model','No capacity certification','No separate adverse-open slippage','Cash dividend payment times absent; receivables not spendable','Only the two known noncash actions checked; not exhaustive company-action coverage'],
        'orders_enabled':False,'promotion':'NOT_PROMOTED'})
    p,cal,frames,_=run.inputs(ROOT/'data/capture_20261104_v2',ROOT/'data/tencent_20261104')
    index=pd.read_csv(source/'derived/0700_signal_index.csv',index_col=0,parse_dates=True)
    if not index.index.equals(frames['0700.HK'].index):raise ValueError('Signal index calendar mismatch')
    frames['0700.HK']['total_return_index']=index.corrected_index
    scores,_=run.score_panels(p,frames)
    decisions={(r['factor'],r['date']):r for r in json.loads((source/'monthly_signal_comparison.json').read_text())}
    actions=json.loads((source/'actions.json').read_text())
    reports=[];audits=[]
    for name in scores:
        for bps in p['cost_bps_per_side']:
            account=run.replay(p,cal,frames,scores,name,bps)
            exposures=[]
            for action in actions:
                q=sum((Decimal(str(f['quantity']))*(1 if f['side']=='BUY' else -1) for f in account['fills']
                       if f['symbol']=='0700.HK' and f['date']<action['ex_date']),Decimal(0))
                if abs(q)>Decimal('1e-10'):raise ValueError('Unsupported material noncash entitlement')
                exposures.append({'child':action['child_symbol'],'ex_date':action['ex_date'],'parent_shares_before_ex_date':str(q),
                                  'material_at_original_tolerance':False})
            for selection in account['selections']:
                if selection['weights']!=decisions[name,selection['date']]['corrected_weights']:raise ValueError('Replay target not verified signal')
            account['known_distribution_boundaries']=exposures
            account['signal_source_sha256']=run.sha(source/'derived/0700_signal_index.csv')
            account['all_corporate_actions_certified']=False
            old=json.loads((ROOT/'results_v2'/f'{name}_{bps}bps.json').read_text())
            diagnostic=audit.audit_account(account,p,cal,frames)
            if not diagnostic['arithmetic_consistent']:raise ValueError('Cash/position audit failed')
            diagnostic['metrics']=metrics_check(account,p)
            diagnostic['known_distribution_boundaries']=exposures
            target=output/f'{name}_{bps}bps.json';run.write(target,account)
            diagnostic['result_sha256']=run.sha(target);audits.append(diagnostic)
            reports.append({'factor':name,'cost_bps':bps,'old_metrics':old['metrics'],'corrected_metrics':account['metrics'],
                            'old_fills':len(old['fills']),'corrected_fills':len(account['fills']),
                            'fill_path_identical':account['fills']==old['fills'],
                            'known_distribution_boundaries':exposures,
                            'equal_weight_increment_certified':False,'promotion':'NOT_PROMOTED'})
    if any(run.sha(path)!=digest for path,digest in bindings.items()):raise ValueError('Registered file changed during replay')
    run.write(output/'independent_arithmetic.json',{'accounts':audits,'all_consistent':True,
                'scope':'Separate Decimal ledger arithmetic and metric formulas, same raw sources. Does not independently certify optimal order allocation or actual venue execution.'})
    run.write(output/'summary.json',{'accounts':reports,'orders_enabled':False,'promotion':'NOT_PROMOTED',
                'created_at_utc':datetime.now(timezone.utc).isoformat(),'source_action_signal_verification_sha256':run.sha(source/'signal_verification.json')})
    print(json.dumps([{'factor':r['factor'],'cost_bps':r['cost_bps'],'old_net_return':r['old_metrics']['all']['net_return'],
                      'corrected_net_return':r['corrected_metrics']['all']['net_return'],
                      'corrected_2025_return':r['corrected_metrics']['oos']['net_return'],'fill_path_identical':r['fill_path_identical']} for r in reports],indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();main(args.source,args.output)
